package dev.tierzero.backend.domain;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;

/** Brightvault's business records. All data is synthetic. */
public final class Models {

    private Models() {
    }

    public record Customer(String id, String email, String name, String role, String team) {
    }

    public record Subscription(String customerId, String plan, String billingPeriod, int seats, BigDecimal price, LocalDate renewsOn) {
    }

    public record Invoice(String id, String customerId, LocalDate date, BigDecimal amount, String description, String billingPeriod,
            boolean chargebackOpen) {
    }

    public record Refund(String id, String invoiceId, String customerId, BigDecimal amount, String status, String policyNote,
            String customerNote, String reason, String requestedBy, Instant requestedAt, String decidedBy, Instant decidedAt) {

        public static final String APPROVED = "approved";
        public static final String PENDING = "pending_approval";
        public static final String DECLINED = "declined";
        public static final String REJECTED = "rejected";

        public Refund decided(String newStatus, String by, Instant at) {
            return new Refund(id, invoiceId, customerId, amount, newStatus, policyNote, customerNote, reason, requestedBy, requestedAt, by, at);
        }

        /** What the customer sees: no internal reasoning, no staff ids. */
        public CustomerRefund forCustomer() {
            return new CustomerRefund(id, invoiceId, amount, status, customerNote, requestedAt, decidedAt);
        }
    }

    public record CustomerRefund(String id, String invoiceId, BigDecimal amount, String status, String note, Instant requestedAt,
            Instant decidedAt) {
    }

    public record Ticket(String id, String customerId, String summary, String category, String severity, String createdBy, Instant createdAt) {
    }

    public record StaffMember(String id, String email, String name, boolean teamLead) {
    }
}
