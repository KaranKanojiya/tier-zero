package dev.tierzero.backend.auth;

import java.util.Map;

import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Token introspection for the agent service: it holds no signing key, so it asks here who a token
 * belongs to before using the role to decide which documents the caller may read.
 */
@RestController
public class MeController {

    @GetMapping("/auth/me")
    public Map<String, Object> me(@AuthenticationPrincipal Jwt jwt) {
        Caller c = TokenService.fromJwt(jwt);
        return Map.of("subject", c.subject(), "email", c.email(), "name", c.name(), "role", c.role(), "scopes", c.scopes(),
                "expires_at", jwt.getExpiresAt() == null ? "" : jwt.getExpiresAt().toString());
    }
}
