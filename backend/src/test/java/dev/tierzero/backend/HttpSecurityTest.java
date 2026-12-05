package dev.tierzero.backend;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {"tierzero.jwt-secret=test-secret-test-secret-test-secret-123", "tierzero.demo-login=true"})
class HttpSecurityTest {

    @LocalServerPort
    int port;

    final HttpClient http = HttpClient.newHttpClient();

    HttpResponse<String> send(String method, String path, String token, String body) throws Exception {
        HttpRequest.Builder b = HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
                .header("Content-Type", "application/json").header("Accept", "application/json, text/event-stream")
                .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(body));
        if (token != null) {
            b.header("Authorization", "Bearer " + token);
        }
        return http.send(b.build(), HttpResponse.BodyHandlers.ofString());
    }

    String login(String user) throws Exception {
        HttpResponse<String> r = send("POST", "/auth/demo-login", null, "{\"user\":\"" + user + "\"}");
        assertThat(r.statusCode()).isEqualTo(200);
        Matcher m = Pattern.compile("\"access_token\":\"([^\"]+)\"").matcher(r.body());
        assertThat(m.find()).isTrue();
        return m.group(1);
    }

    @Test
    void mcpEndpointRequiresAToken() throws Exception {
        String init = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2025-06-18\","
                + "\"capabilities\":{},\"clientInfo\":{\"name\":\"t\",\"version\":\"1\"}}}";
        assertThat(send("POST", "/mcp", null, init).statusCode()).isEqualTo(401);
        assertThat(send("POST", "/mcp", "not-a-token", init).statusCode()).isEqualTo(401);
        assertThat(send("POST", "/mcp", login("alice"), init).statusCode()).isEqualTo(200);
    }

    @Test
    void staffApiNeedsStaffAndApprovalNeedsATeamLead() throws Exception {
        assertThat(send("GET", "/api/refunds", login("alice"), null).statusCode()).isEqualTo(403);
        assertThat(send("GET", "/api/refunds", login("sam"), null).statusCode()).isEqualTo(200);
        assertThat(send("POST", "/api/refunds/RF-1/approve", login("sam"), null).statusCode()).isEqualTo(403);
        assertThat(send("POST", "/api/refunds/RF-1/approve", login("tina"), null).statusCode()).isEqualTo(404);
        assertThat(send("POST", "/api/refunds/RF-1/approve", login("karan"), null).statusCode()).isEqualTo(404);
    }

    @Test
    void introspectionReturnsTheVerifiedIdentityOnly() throws Exception {
        HttpResponse<String> me = send("GET", "/auth/me", login("carol"), null);
        assertThat(me.statusCode()).isEqualTo(200);
        assertThat(me.body()).contains("\"role\":\"business\"").contains("c-carol");
        assertThat(send("GET", "/auth/me", null, null).statusCode()).isEqualTo(401);
        // a token with role=staff written by anyone without the key is refused
        String forged = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzLXRpbmEiLCJyb2xlIjoic3RhZmYiLCJpc3MiOiJ0aWVyLXplcm8tYmFja2VuZCJ9.c2lnbmF0dXJl";
        assertThat(send("GET", "/auth/me", forged, null).statusCode()).isEqualTo(401);
    }

    @Test
    void unknownDemoUsersGetNoToken() throws Exception {
        assertThat(send("POST", "/auth/demo-login", null, "{\"user\":\"mallory\"}").statusCode()).isEqualTo(401);
        assertThat(send("POST", "/auth/demo-login", null, "{\"user\":\"../admin\"}").statusCode()).isEqualTo(401);
    }
}
