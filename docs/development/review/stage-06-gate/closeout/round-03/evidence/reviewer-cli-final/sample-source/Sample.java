
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.*;
import java.util.ArrayList;
import java.util.Properties;
import java.util.concurrent.atomic.AtomicBoolean;

class Sample {
    static void send(com.sun.net.httpserver.HttpExchange exchange, int status, String contentType, String payload) throws java.io.IOException {
        byte[] body = payload.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", contentType);
        exchange.getResponseHeaders().add("Access-Control-Allow-Origin", "*");
        exchange.sendResponseHeaders(status, body.length);
        try (var stream = exchange.getResponseBody()) { stream.write(body); }
    }
    public static void main(String[] args) throws Exception {
        var loader = new URLClassLoader(new URL[]{Path.of(System.getenv("SAMPLE_SQLITE_JAR")).toUri().toURL()});
        var driver = (Driver) loader.loadClass("org.sqlite.JDBC").getConstructor().newInstance();
        var receipts = new ArrayList<String>();
        try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
             var sql = db.createStatement()) {
            sql.execute("CREATE TABLE IF NOT EXISTS proof (id INTEGER PRIMARY KEY)");
            sql.execute("INSERT INTO proof DEFAULT VALUES");
            try (var rows = sql.executeQuery("SELECT id FROM proof ORDER BY id")) {
                while (rows.next()) receipts.add("\"receipt-" + rows.getInt(1) + "\"");
            }
        }
        String state = "{\"rows\":" + receipts.size() + ",\"pid\":" + ProcessHandle.current().pid()
                       + ",\"receipts\":[" + String.join(",", receipts) + "]}";
        String fault = "{\"faultPoint\":\"after-insert-before-commit\",\"rolledBack\":true}";
        var injected = new AtomicBoolean();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", Integer.parseInt(args[0])), 0);
        server.createContext("/state", exchange -> send(exchange, 200, "application/json", state));
        server.createContext("/events", exchange ->
            send(exchange, 200, "text/event-stream", "id: 1\nevent: proof\ndata: " + state + "\n\n"));
        server.createContext("/fault-result", exchange ->
            send(exchange, 200, "application/json", injected.get() ? fault : "{}"));
        server.createContext("/fault", exchange -> {
            if (!exchange.getRequestMethod().equals("POST")) {
                send(exchange, 405, "application/json", "{}");
                return;
            }
            try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
                 var sql = db.createStatement()) {
                db.setAutoCommit(false);
                sql.execute("INSERT INTO proof DEFAULT VALUES");
                db.rollback();
                injected.set(true);
            } catch (SQLException error) {
                send(exchange, 500, "application/json", "{}");
                return;
            }
            send(exchange, 503, "application/json", fault);
        });
        server.start();
    }
}
