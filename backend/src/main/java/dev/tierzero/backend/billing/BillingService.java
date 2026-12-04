package dev.tierzero.backend.billing;

import java.time.Clock;
import java.time.LocalDate;

import org.springframework.stereotype.Service;

import dev.tierzero.backend.auth.AccessDenied;
import dev.tierzero.backend.domain.Models.Invoice;
import dev.tierzero.backend.domain.Models.Refund;
import dev.tierzero.backend.domain.Store;

@Service
public class BillingService {

    private final Store store;
    private final Clock clock;

    public BillingService(Store store, Clock clock) {
        this.store = store;
        this.clock = clock;
    }

    /** A refund request for one of the caller's own invoices. Someone else's invoice looks the same as a missing one. */
    public synchronized Refund requestRefund(String customerId, String invoiceId, String reason, String requestedBy) {
        Invoice invoice = store.invoice(invoiceId).filter(i -> i.customerId().equals(customerId))
                .orElseThrow(() -> new AccessDenied("no invoice " + invoiceId + " on your account"));
        boolean already = store.refundForInvoice(invoiceId).isPresent();
        RefundPolicy.Decision d = RefundPolicy.decide(invoice, LocalDate.now(clock), already);
        Refund refund = new Refund(store.nextRefundId(), invoiceId, customerId, invoice.amount(), d.status(), d.note(), d.customerNote(),
                reason == null ? "" : reason.strip(), requestedBy, clock.instant(), Refund.APPROVED.equals(d.status()) ? "policy" : null,
                Refund.APPROVED.equals(d.status()) ? clock.instant() : null);
        return store.save(refund);
    }

    /** Team lead decision on a pending refund. */
    public synchronized Refund decide(String refundId, boolean approve, String lead) {
        Refund r = store.refund(refundId).orElseThrow(() -> new IllegalArgumentException("no refund " + refundId));
        if (!Refund.PENDING.equals(r.status())) {
            throw new IllegalStateException("refund " + refundId + " is " + r.status() + ", not pending");
        }
        return store.save(r.decided(approve ? Refund.APPROVED : Refund.DECLINED, lead, clock.instant()));
    }
}
