package dev.tierzero.backend.auth;

import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.Set;

import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;

import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.stereotype.Service;

import com.nimbusds.jose.jwk.source.ImmutableSecret;

import dev.tierzero.backend.TierZeroProperties;

/**
 * Issues and verifies HS256 access tokens. In production these would come from an identity
 * provider (Keycloak, Auth0, Entra ID) and this service would only verify them.
 */
@Service
public class TokenService {

    public static final String ISSUER = "tier-zero-backend";

    private final NimbusJwtEncoder encoder;
    private final JwtDecoder decoder;
    private final Duration ttl;
    private final Clock clock;

    public TokenService(TierZeroProperties props, Clock clock) {
        String secret = props.jwtSecret();
        if (secret == null || secret.getBytes(StandardCharsets.UTF_8).length < 32) {
            throw new IllegalStateException("TZ_JWT_SECRET must be set to at least 32 bytes (`make backend` creates one in .env)");
        }
        SecretKey key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        this.encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
        this.decoder = NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
        this.ttl = Duration.ofMinutes(props.tokenTtlMinutes());
        this.clock = clock;
    }

    public JwtDecoder decoder() {
        return decoder;
    }

    public String issue(Caller c) {
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer(ISSUER)
                .subject(c.subject())
                .issuedAt(clock.instant())
                .expiresAt(clock.instant().plus(ttl))
                .claim("email", c.email())
                .claim("name", c.name())
                .claim("role", c.role())
                .claim("scope", String.join(" ", c.scopes()))
                .build();
        return encoder.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
    }

    public long ttlSeconds() {
        return ttl.toSeconds();
    }

    /** Verifies signature, expiry and issuer; throws AccessDenied otherwise. */
    public Caller verify(String bearer) {
        if (bearer == null || bearer.isBlank()) {
            throw new AccessDenied("not signed in");
        }
        String token = bearer.regionMatches(true, 0, "Bearer ", 0, 7) ? bearer.substring(7).strip() : bearer.strip();
        try {
            return fromJwt(decoder.decode(token));
        } catch (JwtException e) {
            throw new AccessDenied("sign-in is invalid or expired");
        }
    }

    public static Caller fromJwt(Jwt jwt) {
        if (!ISSUER.equals(jwt.getClaimAsString("iss"))) {
            throw new AccessDenied("token was not issued by Brightvault");
        }
        String scope = jwt.getClaimAsString("scope");
        Set<String> scopes = scope == null ? Set.of() : new LinkedHashSet<>(Arrays.asList(scope.split(" ")));
        return new Caller(jwt.getSubject(), jwt.getClaimAsString("email"), jwt.getClaimAsString("name"), jwt.getClaimAsString("role"),
                Set.copyOf(scopes));
    }
}
