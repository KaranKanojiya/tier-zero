package dev.tierzero.backend.auth;

import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

import dev.tierzero.backend.TierZeroProperties;

/**
 * Password-less sign-in for the synthetic demo users, so the agent can be tried as different
 * people. Stands in for a real identity provider's login; disabled with TZ_DEMO_LOGIN=false.
 */
@RestController
public class DemoLoginController {

    public record LoginRequest(String user) {
    }

    private final Directory directory;
    private final TokenService tokens;
    private final boolean enabled;

    public DemoLoginController(Directory directory, TokenService tokens, TierZeroProperties props) {
        this.directory = directory;
        this.tokens = tokens;
        this.enabled = props.demoLogin();
    }

    @PostMapping("/auth/demo-login")
    public ResponseEntity<Map<String, Object>> login(@RequestBody LoginRequest req) {
        if (!enabled) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).build();
        }
        return directory.byUsername(req.user())
                .<ResponseEntity<Map<String, Object>>>map(c -> ResponseEntity.ok(Map.of(
                        "access_token", tokens.issue(c),
                        "token_type", "Bearer",
                        "expires_in", tokens.ttlSeconds(),
                        "user", Map.of("subject", c.subject(), "email", c.email(), "name", c.name(), "role", c.role(), "scopes", c.scopes()))))
                .orElseGet(() -> ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(Map.of("error", "unknown demo user")));
    }
}
