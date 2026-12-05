package servicedesk;

import org.junit.jupiter.api.*;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.openqa.selenium.*;
import org.openqa.selenium.chrome.ChromeDriver;
import org.openqa.selenium.chrome.ChromeOptions;
import org.openqa.selenium.firefox.FirefoxDriver;
import org.openqa.selenium.firefox.FirefoxOptions;
import org.openqa.selenium.support.ui.*;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import java.nio.file.*;
import java.sql.*;
import java.time.Duration;
import java.util.*;

import static org.junit.jupiter.api.Assertions.*;

class ServiceDeskTest {
    WebDriver driver;
    WebDriverWait wait;
    Connection db;
    String base, prefix, email, name;
    long userId;
    final String password = "Selenium-test-password-42";

    static String env(String name) {
        String value = System.getenv(name);
        if (value == null || value.isBlank()) throw new IllegalStateException("Set " + name);
        return value;
    }

    @BeforeEach void fixture() throws Exception {
        base = env("E2E_BASE_URL").replaceAll("/$", "");
        db = DriverManager.getConnection(env("E2E_JDBC_URL"), env("E2E_DB_USER"), env("E2E_DB_PASSWORD"));
        prefix = "e2e-" + UUID.randomUUID() + "-";
        email = prefix + "user@example.com";
        name = "Selenium " + prefix;
        String salt = UUID.randomUUID().toString().replace("-", "");
        int iterations = 600000;
        byte[] digest = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                .generateSecret(new PBEKeySpec(password.toCharArray(), salt.getBytes(java.nio.charset.StandardCharsets.UTF_8), iterations, 256)).getEncoded();
        String hash = "pbkdf2:sha256:" + iterations + "$" + salt + "$" + HexFormat.of().formatHex(digest);
        try (PreparedStatement query = db.prepareStatement("INSERT INTO users(name,email,password_hash) VALUES (?,?,?) RETURNING id")) {
            query.setString(1,name); query.setString(2,email); query.setString(3,hash);
            try (ResultSet result = query.executeQuery()) { result.next(); userId = result.getLong(1); }
        }
    }

    void browser(String browser) {
        // Selenium Manager resolves drivers and downloads Chrome for Testing when absent.
        // No headless flags: both browsers always open visible windows.
        if (browser.equals("chrome")) {
            ChromeOptions options = new ChromeOptions();
            String binary = System.getenv("E2E_CHROME_BINARY");
            if (binary != null) options.setBinary(binary);
            driver = new ChromeDriver(options);
        } else {
            FirefoxOptions options = new FirefoxOptions();
            String binary = System.getenv("E2E_FIREFOX_BINARY");
            if (binary != null) options.setBinary(binary);
            driver = new FirefoxDriver(options);
        }
        driver.manage().window().setSize(new Dimension(1360, 960));
        wait = new WebDriverWait(driver, Duration.ofSeconds(15));
        driver.manage().timeouts().scriptTimeout(Duration.ofSeconds(20));
    }

    @AfterEach void cleanup(TestInfo info) throws Exception {
        try {
            if (driver != null) {
                try {
                    Path directory = Path.of("target", "screenshots"); Files.createDirectories(directory);
                    Files.write(directory.resolve((info.getTestMethod().orElseThrow().getName()+info.getDisplayName()).replaceAll("[^a-zA-Z0-9-]", "_") + ".png"),
                            ((TakesScreenshot)driver).getScreenshotAs(OutputType.BYTES));
                } finally { driver.quit(); }
            }
        } finally {
            if (db != null) {
                try {
                    if (prefix != null) {
                        try (PreparedStatement query = db.prepareStatement("DELETE FROM incidents WHERE left(title,?)=?")) {
                            query.setInt(1,prefix.length()); query.setString(2,prefix); query.executeUpdate();
                        }
                        try (PreparedStatement query = db.prepareStatement("DELETE FROM users WHERE id=?")) { query.setLong(1,userId); query.executeUpdate(); }
                    }
                } finally { db.close(); }
            }
        }
    }

    // getText() returns text as displayed, which CSS may uppercase; textContent is the real text.
    String text(By by) { return wait.until(ExpectedConditions.visibilityOfElementLocated(by)).getDomProperty("textContent").trim(); }
    String priorityBadge() { return text(By.cssSelector("#badges > span")); }
    String statusBadge() { return text(By.cssSelector("#status-button > span")); }
    WebElement visible(String id) { return wait.until(ExpectedConditions.visibilityOfElementLocated(By.id(id))); }
    WebElement element(String id) { return driver.findElement(By.id(id)); }
    void click(String id) { wait.until(ExpectedConditions.elementToBeClickable(By.id(id))).click(); }
    void fill(String id, String text) { WebElement field = visible(id); field.sendKeys(Keys.chord(Keys.CONTROL, "a"), Keys.BACK_SPACE); field.sendKeys(text); assertEquals(text, field.getDomProperty("value"), "Input value for " + id); }
    Object js(String script, Object... args) { return ((JavascriptExecutor)driver).executeScript(script,args); }
    void visit(String path) { driver.get(base + path); }
    void path(String expected) { wait.until(d -> d.getCurrentUrl().equals(base + expected)); }
    void submitLogin() { fill("email",email); fill("password",password); click("login-submit"); }
    void signIn() {
        visit("/login"); submitLogin(); path("/incidents"); wait.until(d -> !element("loading").isDisplayed());
    }
    void countRequests() { js("window.requests=0; const original=window.fetch; window.fetch=(...args)=>{window.requests++;return original(...args)}"); }
    void error(String field, String message) { assertEquals(message,visible(field + "-error").getText()); }
    long ownIncidentCount() throws SQLException {
        try (PreparedStatement query = db.prepareStatement("SELECT count(*) FROM incidents WHERE left(title,?)=?")) {
            query.setInt(1,prefix.length()); query.setString(2,prefix);
            try (ResultSet result = query.executeQuery()) { result.next(); return result.getLong(1); }
        }
    }
    long seed(String suffix) throws SQLException {
        try (PreparedStatement query = db.prepareStatement("INSERT INTO incidents(title,description,priority) VALUES (?,?,'low') RETURNING id")) {
            query.setString(1,prefix+suffix); query.setString(2,"Line one\n  Line two");
            try (ResultSet result = query.executeQuery()) { result.next(); return result.getLong(1); }
        }
    }
    String status(long id) {
        try (PreparedStatement query = db.prepareStatement("SELECT status FROM incidents WHERE id=?")) {
            query.setLong(1,id); try (ResultSet result = query.executeQuery()) { result.next(); return result.getString(1); }
        } catch (SQLException e) { throw new RuntimeException(e); }
    }
    WebElement statusOption(String value) { return driver.findElement(By.cssSelector("#status-menu [data-value='" + value + "']")); }
    void seedComment(long id, String text) throws SQLException {
        try (PreparedStatement query = db.prepareStatement("INSERT INTO comments(incident_id,user_id,comment) VALUES (?,?,?)")) {
            query.setLong(1,id); query.setLong(2,userId); query.setString(3,text); query.executeUpdate();
        }
    }
    void create(String suffix) {
        visit("/incidents/edit"); visible("incident-form");
        assertFalse(element("status-field").isDisplayed());
        assertEquals("",element("priority").getDomProperty("value"));
        fill("title",prefix+suffix); fill("description","Line one\n  Line two");
        new Select(element("priority")).selectByValue("high"); click("save");
        wait.until(ExpectedConditions.urlContains("/incidents/detail?id="));
        assertEquals(prefix+suffix,text(By.id("incident-title")));
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void authenticationAndReturnPath(String browser) throws Exception {
        browser(browser);
        long id = seed("auth");
        String target = "/incidents/detail?id=" + id;
        visit(target); wait.until(ExpectedConditions.urlContains("/login?next="));
        assertEquals(target,java.net.URLDecoder.decode(driver.getCurrentUrl().split("next=",2)[1],java.nio.charset.StandardCharsets.UTF_8));
        fill("email",email); fill("password","wrong"); click("login-submit");
        assertEquals("Invalid email or password",visible("error-banner").getText());
        assertEquals(email,element("email").getDomProperty("value"));
        assertEquals("",element("password").getDomProperty("value"));
        fill("password",password); click("login-submit"); path(target); visible("content");
        assertNotNull(js("return localStorage.getItem('access_token')"));
        assertNotNull(js("return localStorage.getItem('refresh_token')"));
        visit("/login"); path("/incidents");
        click("logout"); path("/login");
        assertNull(js("return localStorage.getItem('access_token')"));
        assertNull(js("return localStorage.getItem('refresh_token')"));
        visit("/login?next=//example.com"); submitLogin(); path("/incidents");
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void incidentCrudCommentsAndDeleteDialog(String browser) throws Exception {
        browser(browser); signIn(); create("created");
        assertEquals("High",priorityBadge());
        assertEquals("Open",statusBadge());
        assertEquals("Line one\n  Line two",element("incident-description").getDomProperty("textContent"));
        assertEquals("No comments yet.",visible("no-comments").getText());
        fill("comment","First comment\n  Details"); click("post-comment");
        wait.until(d -> d.findElements(By.cssSelector("#comments li")).size()==1);
        fill("comment","Second comment"); click("post-comment");
        wait.until(d -> d.findElements(By.cssSelector("#comments li")).size()==2);
        List<WebElement> comments = driver.findElements(By.cssSelector("#comments li"));
        assertEquals(name,comments.getLast().findElement(By.tagName("strong")).getText());
        assertEquals("Second comment",comments.getLast().findElement(By.tagName("p")).getText());
        assertEquals("",element("comment").getDomProperty("value"));
        String detail = driver.getCurrentUrl();
        click("edit"); visible("incident-form");
        assertEquals(prefix+"created",element("title").getDomProperty("value"));
        assertEquals("high",element("priority").getDomProperty("value"));
        fill("title",prefix+"edited"); fill("description","Updated description");
        new Select(element("priority")).selectByValue("medium");
        new Select(element("status")).selectByValue("in_progress"); click("save");
        wait.until(d -> d.getCurrentUrl().equals(detail));
        assertEquals(prefix+"edited",text(By.id("incident-title")));
        assertEquals("In progress",statusBadge());
        assertEquals("Medium",priorityBadge());
        assertEquals("Updated description",element("incident-description").getText());
        click("delete"); visible("delete-dialog");
        assertEquals("Delete \""+prefix+"edited\"? Its comments will be deleted too. This can't be undone.",element("delete-message").getText());
        click("delete-cancel"); wait.until(d -> !element("delete-dialog").isDisplayed());
        assertEquals(1,ownIncidentCount());
        click("delete"); click("delete-confirm"); path("/incidents");
        assertEquals(0,ownIncidentCount());
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void changeStatusFromDetail(String browser) throws Exception {
        browser(browser); long id=seed("status"); signIn();
        By row = By.cssSelector("#incidents tr[data-incident-id='" + id + "']");
        wait.until(ExpectedConditions.visibilityOfElementLocated(row)).findElement(By.tagName("a")).click();
        visible("content");
        click("status-button"); visible("status-menu");
        assertEquals("true",statusOption("open").getDomAttribute("aria-selected"));
        statusOption("in_progress").click();
        wait.until(d -> status(id).equals("in_progress"));
        wait.until(d -> "true".equals(statusOption("in_progress").getDomAttribute("aria-selected")));
        assertFalse(element("status-menu").isDisplayed());
        // Back to the list shows the new status, not the copy cached before the change.
        driver.navigate().back(); path("/incidents");
        wait.until(d -> d.findElement(row).getText().toLowerCase().contains("in progress"));
        visit("/incidents/detail?id="+id); visible("content");
        // Keyboard: open with the arrow key, move down to Closed, pick it with Enter.
        element("status-button").sendKeys(Keys.ARROW_DOWN); visible("status-menu");
        driver.switchTo().activeElement().sendKeys(Keys.ARROW_DOWN);
        driver.switchTo().activeElement().sendKeys(Keys.ENTER);
        wait.until(d -> status(id).equals("closed"));
        // Escape closes the menu without saving.
        click("status-button"); visible("status-menu");
        driver.switchTo().activeElement().sendKeys(Keys.ESCAPE);
        wait.until(d -> !element("status-menu").isDisplayed());
        assertEquals("closed",status(id));
        visit("/incidents/detail?id="+id); visible("content");
        assertEquals("true",statusOption("closed").getDomAttribute("aria-selected"));
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void paginationAndBack(String browser) throws Exception {
        browser(browser);
        for (int i=0;i<12;i++) seed("page-"+i);
        signIn();
        assertEquals(10,driver.findElements(By.cssSelector("#incidents tr")).size());
        assertEquals("Previous",driver.findElement(By.cssSelector("#pagination [aria-disabled]")).getText());
        assertEquals("1",driver.findElement(By.cssSelector("#pagination [aria-current]")).getText());
        driver.findElement(By.cssSelector("#pagination a[href='/incidents?page=2']")).click();
        path("/incidents?page=2"); visible("pagination");
        assertEquals("2",driver.findElement(By.cssSelector("#pagination [aria-current]")).getText());
        driver.navigate().back(); path("/incidents"); visible("pagination");
        assertEquals("1",driver.findElement(By.cssSelector("#pagination [aria-current]")).getText());
        long count;
        try (Statement query=db.createStatement(); ResultSet result=query.executeQuery("SELECT count(*) FROM incidents")) { result.next(); count=result.getLong(1); }
        long last=(count+9)/10;
        visit("/incidents?page="+last); visible("pagination");
        assertEquals("Next",driver.findElement(By.cssSelector("#pagination [aria-disabled]")).getText());
        visit("/incidents?page="+(last+1)); assertTrue(visible("past-end").getText().contains("This page is empty."));
        visit("/incidents?page=invalid"); visible("pagination");
        assertEquals("1",driver.findElement(By.cssSelector("#pagination [aria-current]")).getText());
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void everyClientValidationRuleBlocksRequests(String browser) throws Exception {
        browser(browser); visit("/login"); countRequests();
        click("login-submit"); error("email","Enter your email."); error("password","Enter your password.");
        assertEquals(0L,js("return window.requests"));
        submitLogin(); path("/incidents"); visit("/incidents/edit"); visible("incident-form"); countRequests();
        click("save"); error("title","Enter a title."); error("description","Enter a description."); error("priority","Choose a priority.");
        assertEquals(0L,js("return window.requests")); assertEquals(0,ownIncidentCount());
        long id=seed("validation"); visit("/incidents/edit?id="+id); visible("incident-form"); countRequests();
        js("document.getElementById('status').selectedIndex=-1");
        click("save"); error("status","Choose a status."); assertEquals(0L,js("return window.requests"));
        visit("/incidents/detail?id="+id); visible("content"); countRequests();
        click("post-comment"); error("comment","Write a comment."); assertEquals(0L,js("return window.requests"));
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void refreshAndExpiredSession(String browser) throws Exception {
        browser(browser); long id=seed("refresh"); signIn();
        String refresh=(String)js("return localStorage.getItem('refresh_token')");
        js("localStorage.setItem('access_token','invalid-access-token')");
        visit("/incidents/detail?id="+id); visible("content");
        assertNotEquals("invalid-access-token",js("return localStorage.getItem('access_token')"));
        assertEquals(refresh,js("return localStorage.getItem('refresh_token')"));
        assertEquals(1L, js("return performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname==='/api/auth/refresh').length"), "Concurrent detail requests share one refresh");
        // Both detail requests encounter a 401 and the API wrapper recovers.
        js("localStorage.setItem('access_token','invalid');localStorage.setItem('refresh_token','invalid')");
        visit("/incidents/detail?id="+id); wait.until(ExpectedConditions.urlContains("/login?next="));
        assertNull(js("return localStorage.getItem('access_token')"));
        assertNull(js("return localStorage.getItem('refresh_token')"));
    }

    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void notFoundAndErrorStates(String browser) throws Exception {
        browser(browser); signIn();
        for (String route:List.of("/incidents/detail","/incidents/detail?id=2147483647","/incidents/edit?id=2147483647")) {
            visit(route); assertTrue(visible("not-found").getText().contains("Incident not found."));
        }
        long id=seed("errors"); visit("/incidents/detail?id="+id); visible("content");
        js("window.realFetch=window.fetch;window.fetch=()=>Promise.reject(new TypeError('Network failure'))");
        fill("comment","Network check"); click("post-comment");
        assertEquals("Couldn't reach the server. Check your connection and try again.",visible("comment-banner").getText());
        js("window.fetch=()=>Promise.resolve(new Response(JSON.stringify({error:'internal_error',message:'Test server error'}),{status:500,headers:{'Content-Type':'application/json'}}))");
        click("post-comment"); assertEquals("Test server error",visible("comment-banner").getText());
        js("window.fetch=window.realFetch");
    }
    @ParameterizedTest @ValueSource(strings={"chrome","firefox"})
    void deletedAuthorAndLocalDates(String browser) throws Exception {
        browser(browser); long id=seed("deleted-author"); seedComment(id,"Preserved comment\n  Second line");
        // Clear this comment's author exactly as ON DELETE SET NULL would do.
        try (PreparedStatement query=db.prepareStatement("UPDATE comments SET user_id=NULL WHERE incident_id=?")) {
            query.setLong(1,id); query.executeUpdate();
        }
        signIn(); visit("/incidents/detail?id="+id); visible("content");
        assertEquals("Deleted user",driver.findElement(By.cssSelector("#comments strong")).getText());
        assertEquals("Preserved comment\n  Second line",driver.findElement(By.cssSelector("#comments p")).getDomProperty("textContent"));
        for (WebElement date:driver.findElements(By.tagName("time"))) {
            assertEquals(js("return new Intl.DateTimeFormat(undefined,{dateStyle:'short',timeStyle:'short'}).format(new Date(arguments[0]))",date.getDomAttribute("datetime")),date.getDomProperty("textContent"));
        }
        // Detail remains usable on a narrow viewport without horizontal page overflow.
        driver.manage().window().setSize(new Dimension(420,900));
        assertTrue((Boolean)js("return document.documentElement.scrollWidth <= window.innerWidth"));
    }

}
