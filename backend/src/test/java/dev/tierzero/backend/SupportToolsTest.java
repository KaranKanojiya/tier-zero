package dev.tierzero.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.model.ToolContext;

import dev.tierzero.backend.auth.AccessDenied;
import dev.tierzero.backend.auth.Caller;
import dev.tierzero.backend.auth.Directory;
import dev.tierzero.backend.auth.TokenService;
import dev.tierzero.backend.billing.BillingService;
import dev.tierzero.backend.domain.Models.Refund;
import dev.tierzero.backend.domain.Store;
import dev.tierzero.backend.mcp.AuditLog;
import dev.tierzero.backend.mcp.SupportTools;

class SupportToolsTest {

    static final String SECRET = "test-secret-test-secret-test-secret-123";
    static final ToolContext CTX = new ToolContext(Map.of());

    Clock clock = Clock.fixed(Instant.parse("2026-12-05T10:00:00Z"), ZoneOffset.UTC);
    Store store;
    Directory directory;
    AuditLog audit;
    SupportTools tools;
    Caller as;

    @BeforeEach
    void setUp() {
        store = new Store(clock);
        directory = new Directory(store);
        audit = new AuditLog(clock);
        TokenService tokens = new TokenService(new TierZeroProperties(SECRET, 60, true), clock);
        tools = new SupportTools(tokens, store, new BillingService(store, clock), audit, clock) {
            @Override
            protected Caller caller(ToolContext ctx) {
                return as;
            }
        };
    }

    void signIn(String user) {
        as = directory.byUsername(user).orElseThrow();
    }

    @Test
    void customerToolsReadOnlyTheSignedInAccount() {
        signIn("alice");
        assertThat(tools.get_my_account(CTX)).containsEntry("email", "alice@example.com");
        assertThat(tools.list_my_invoices(CTX).toString()).contains("INV-1001").doesNotContain("INV-1003");
    }

    @Test
    void refundOutcomesFollowThePolicy() {
        signIn("alice");
        assertThat(tools.request_refund("INV-1001", "changed my mind", CTX).status()).isEqualTo(Refund.APPROVED);
        signIn("carol");
        assertThat(tools.request_refund("INV-1003", "too many seats", CTX).status()).isEqualTo(Refund.PENDING);
        signIn("frank");
        assertThat(tools.request_refund("INV-1004", "x", CTX).status()).isEqualTo(Refund.REJECTED);
    }

    @Test
    void customersNeverSeeInternalLimitsOrStaffIds() {
        signIn("carol");
        var pending = tools.request_refund("INV-1003", "too many seats", CTX);
        assertThat(pending.note()).contains("above what we can refund automatically").doesNotContain("150");
        new BillingService(store, clock).decide(pending.id(), true, "s-tina");
        String seen = tools.list_my_refunds(CTX).toString();
        assertThat(seen).contains("approved").doesNotContain("s-tina").doesNotContain("150");
        signIn("sam");
        assertThat(tools.staff_list_pending_refunds(CTX)).isEmpty();
        assertThat(tools.staff_lookup_customer("carol@example.com", CTX).toString()).contains("$150.00 limit");
    }

    @Test
    void anotherCustomersInvoiceLooksMissingAndIsAudited() {
        signIn("alice");
        assertThatThrownBy(() -> tools.request_refund("INV-1003", "x", CTX)).isInstanceOf(AccessDenied.class)
                .hasMessage("no invoice INV-1003 on your account");
        assertThat(store.refunds(null)).isEmpty();
        assertThat(audit.entries()).last().satisfies(e -> {
            assertThat(e.subject()).isEqualTo("c-alice");
            assertThat(e.outcome()).isEqualTo("denied");
        });
    }

    @Test
    void demoResetRestoresTheSeededData() {
        signIn("alice");
        tools.request_refund("INV-1001", "x", CTX);
        store.reset();
        assertThat(store.refunds(null)).isEmpty();
        assertThat(tools.request_refund("INV-1001", "x", CTX).id()).isEqualTo("RF-501");
    }

    @Test
    void secondRequestForTheSameInvoiceIsRejected() {
        signIn("alice");
        tools.request_refund("INV-1001", "x", CTX);
        assertThat(tools.request_refund("INV-1001", "again", CTX).status()).isEqualTo(Refund.REJECTED);
    }

    @Test
    void scopesAreEnforced() {
        signIn("sam");
        assertThatThrownBy(() -> tools.list_my_invoices(CTX)).isInstanceOf(AccessDenied.class).hasMessageContaining("billing:read");
        assertThat(tools.staff_lookup_customer("alice@example.com", CTX)).containsKey("invoices");
        signIn("alice");
        assertThatThrownBy(() -> tools.staff_lookup_customer("bob@example.com", CTX)).isInstanceOf(AccessDenied.class)
                .hasMessageContaining("staff:read");
        assertThat(audit.entries()).last().satisfies(e -> {
            assertThat(e.subject()).as("refusals are attributed to the caller").isEqualTo("c-alice");
            assertThat(e.outcome()).isEqualTo("denied");
        });
    }

    @Test
    void ticketsAreTiedToTheCallerAndSanitised() {
        signIn("bob");
        var t = tools.create_support_ticket("Sync stuck for two days", "technical", "critical!!", CTX);
        assertThat(t.customerId()).isEqualTo("c-bob");
        assertThat(t.severity()).isEqualTo("normal");
    }
}
