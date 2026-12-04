package dev.tierzero.backend.api;

import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import dev.tierzero.backend.TierZeroProperties;
import dev.tierzero.backend.billing.BillingService;
import dev.tierzero.backend.domain.Models.Refund;
import dev.tierzero.backend.domain.Models.Ticket;
import dev.tierzero.backend.domain.Store;
import dev.tierzero.backend.mcp.AuditLog;

/** For people, not the agent: the refund approval queue, tickets and the audit log. Scopes enforced in SecurityConfig. */
@RestController
@RequestMapping("/api")
public class StaffApi {

    private final Store store;
    private final BillingService billing;
    private final AuditLog audit;
    private final TierZeroProperties props;

    public StaffApi(Store store, BillingService billing, AuditLog audit, TierZeroProperties props) {
        this.store = store;
        this.billing = billing;
        this.audit = audit;
        this.props = props;
    }

    @GetMapping("/refunds")
    public List<Refund> refunds() {
        return store.refunds(null);
    }

    @PostMapping("/refunds/{id}/approve")
    public ResponseEntity<?> approve(@PathVariable String id, @AuthenticationPrincipal Jwt lead) {
        return decide(id, true, lead);
    }

    @PostMapping("/refunds/{id}/decline")
    public ResponseEntity<?> decline(@PathVariable String id, @AuthenticationPrincipal Jwt lead) {
        return decide(id, false, lead);
    }

    private ResponseEntity<?> decide(String id, boolean approve, Jwt lead) {
        try {
            Refund r = billing.decide(id, approve, lead.getSubject());
            audit.record(lead.getSubject(), approve ? "approve_refund" : "decline_refund", Map.of("refund_id", id), "ok", null);
            return ResponseEntity.ok(r);
        } catch (IllegalArgumentException e) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(Map.of("error", e.getMessage()));
        } catch (IllegalStateException e) {
            return ResponseEntity.status(HttpStatus.CONFLICT).body(Map.of("error", e.getMessage()));
        }
    }

    /** Demo only: reseed all data. Disabled when demo login is off. */
    @PostMapping("/demo/reset")
    public ResponseEntity<?> reset(@AuthenticationPrincipal Jwt staff) {
        if (!props.demoLogin()) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).build();
        }
        store.reset();
        audit.record(staff.getSubject(), "demo_reset", Map.of(), "ok", null);
        return ResponseEntity.ok(Map.of("reset", true));
    }

    @GetMapping("/tickets")
    public List<Ticket> tickets() {
        return store.tickets();
    }

    @GetMapping("/audit")
    public List<AuditLog.Entry> audit() {
        return audit.entries();
    }
}
