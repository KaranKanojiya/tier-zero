package dev.tierzero.backend.billing;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;

import dev.tierzero.backend.domain.Models.Invoice;
import dev.tierzero.backend.domain.Models.Refund;

/**
 * The refund rules from the internal refund approval policy, enforced here rather than trusted to
 * the agent: whatever the model says, this decides.
 */
public final class RefundPolicy {

    public static final BigDecimal AGENT_LIMIT = new BigDecimal("150.00");
    public static final int WINDOW_DAYS = 14;

    public record Decision(String status, String note) {
    }

    private RefundPolicy() {
    }

    public static Decision decide(Invoice invoice, LocalDate today, boolean alreadyRefunded) {
        if (alreadyRefunded) {
            return new Decision(Refund.REJECTED, "this charge already has a refund or a pending request");
        }
        if (invoice.chargebackOpen()) {
            return new Decision(Refund.REJECTED, "a chargeback is open on this charge; the payments team handles it");
        }
        long age = ChronoUnit.DAYS.between(invoice.date(), today);
        List<String> exceptions = new ArrayList<>();
        if (!"annual".equals(invoice.billingPeriod())) {
            exceptions.add("monthly charges are outside the public refund policy");
        }
        if (age > WINDOW_DAYS) {
            exceptions.add("the charge is " + age + " days old, outside the " + WINDOW_DAYS + "-day window");
        }
        if (invoice.amount().compareTo(AGENT_LIMIT) > 0) {
            exceptions.add("$" + invoice.amount() + " is above the $" + AGENT_LIMIT + " limit for automatic approval");
        }
        if (exceptions.isEmpty()) {
            return new Decision(Refund.APPROVED, "annual plan within " + WINDOW_DAYS + " days and within the automatic limit");
        }
        return new Decision(Refund.PENDING, "needs team lead approval: " + String.join("; ", exceptions));
    }
}
