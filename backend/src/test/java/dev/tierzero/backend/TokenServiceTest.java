package dev.tierzero.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Set;

import org.junit.jupiter.api.Test;

import dev.tierzero.backend.auth.AccessDenied;
import dev.tierzero.backend.auth.Caller;
import dev.tierzero.backend.auth.TokenService;

class TokenServiceTest {

    static final Caller ALICE = new Caller("c-alice", "alice@example.com", "Alice", "customer", Set.of("billing:read"));

    TokenService service(String secret, Clock clock) {
        return new TokenService(new TierZeroProperties(secret, 60, true), clock);
    }

    @Test
    void roundTripsIdentityAndScopes() {
        TokenService t = service("a".repeat(32), Clock.systemUTC());
        Caller back = t.verify("Bearer " + t.issue(ALICE));
        assertThat(back).isEqualTo(ALICE);
    }

    @Test
    void rejectsTamperedForeignAndExpiredTokens() {
        TokenService t = service("a".repeat(32), Clock.systemUTC());
        String token = t.issue(ALICE);
        String tampered = token.substring(0, token.length() - 3) + (token.endsWith("AAA") ? "BBB" : "AAA");
        assertThatThrownBy(() -> t.verify(tampered)).isInstanceOf(AccessDenied.class);
        assertThatThrownBy(() -> service("b".repeat(32), Clock.systemUTC()).verify(token)).isInstanceOf(AccessDenied.class);
        String old = service("a".repeat(32), Clock.fixed(Instant.parse("2020-01-01T00:00:00Z"), ZoneOffset.UTC)).issue(ALICE);
        assertThatThrownBy(() -> t.verify(old)).isInstanceOf(AccessDenied.class);
        assertThatThrownBy(() -> t.verify("")).isInstanceOf(AccessDenied.class).hasMessage("not signed in");
    }

    @Test
    void refusesToStartWithAWeakSecret() {
        assertThatThrownBy(() -> service("short", Clock.systemUTC())).isInstanceOf(IllegalStateException.class);
        assertThatThrownBy(() -> service(null, Clock.systemUTC())).isInstanceOf(IllegalStateException.class);
    }
}
