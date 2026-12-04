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

    /**
     * @param note         the full reasoning, for staff (may mention internal limits)
     * @param customerNote what the customer may be told: no internal thresholds
     */
    public record Decision(String status, String note, String customerNote) {
    }

    private RefundPolicy() {
    }

    public static Decision decide(Invoice invoice, LocalDate today, boolean alreadyRefunded) {
        if (alreadyRefunded) {
            String why = "this charge already has a refund or a pending request";
            return new Decision(Refund.REJECTED, why, why);
        }
        if (invoice.chargebackOpen()) {
            return new Decision(Refund.REJECTED, "a chargeback is open on this charge; the payments team handles it",
                    "there is an open dispute with your bank for this charge, so it can't be refunded until that is resolved");
        }
        long age = ChronoUnit.DAYS.between(invoice.date(), today);
        List<String> exceptions = new ArrayList<>();
        List<String> forCustomer = new ArrayList<>();
        if (!"annual".equals(invoice.billingPeriod())) {
            exceptions.add("monthly charges are outside the public refund policy");
            forCustomer.add("monthly charges are outside our standard refund policy");
        }
        if (age > WINDOW_DAYS) {
            exceptions.add("the charge is " + age + " days old, outside the " + WINDOW_DAYS + "-day window");
            forCustomer.add("the charge is outside the " + WINDOW_DAYS + "-day refund window");
        }
        if (invoice.amount().compareTo(AGENT_LIMIT) > 0) {
            exceptions.add("$" + invoice.amount() + " is above the $" + AGENT_LIMIT + " limit for automatic approval");
            forCustomer.add("the amount is above what we can refund automatically");
        }
        if (exceptions.isEmpty()) {
            return new Decision(Refund.APPROVED, "annual plan within " + WINDOW_DAYS + " days and within the automatic limit",
                    "annual plan within the " + WINDOW_DAYS + "-day refund window");
        }
        return new Decision(Refund.PENDING, "needs team lead approval: " + String.join("; ", exceptions),
                "a team lead needs to approve it because " + String.join(" and ", forCustomer));
    }
}
