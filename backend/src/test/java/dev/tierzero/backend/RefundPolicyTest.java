package dev.tierzero.backend;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import java.time.LocalDate;

import org.junit.jupiter.api.Test;

import dev.tierzero.backend.billing.RefundPolicy;
import dev.tierzero.backend.domain.Models.Invoice;
import dev.tierzero.backend.domain.Models.Refund;

class RefundPolicyTest {

    static final LocalDate TODAY = LocalDate.of(2026, 12, 5);

    static Invoice invoice(int daysAgo, String amount, String period, boolean chargeback) {
        return new Invoice("INV-1", "c-1", TODAY.minusDays(daysAgo), new BigDecimal(amount), "x", period, chargeback);
    }

    @Test
    void annualWithinWindowAndLimitIsApprovedAutomatically() {
        assertThat(RefundPolicy.decide(invoice(14, "150.00", "annual", false), TODAY, false).status()).isEqualTo(Refund.APPROVED);
    }

    @Test
    void exceptionsNeedATeamLeadAndSayWhy() {
        var late = RefundPolicy.decide(invoice(15, "99.00", "annual", false), TODAY, false);
        assertThat(late.status()).isEqualTo(Refund.PENDING);
        assertThat(late.note()).contains("15 days old");
        var big = RefundPolicy.decide(invoice(3, "1152.00", "annual", false), TODAY, false);
        assertThat(big.status()).isEqualTo(Refund.PENDING);
        assertThat(big.note()).contains("above the $150.00 limit");
        assertThat(big.customerNote()).doesNotContain("150").contains("above what we can refund automatically");
        var monthly = RefundPolicy.decide(invoice(1, "9.99", "monthly", false), TODAY, false);
        assertThat(monthly.status()).isEqualTo(Refund.PENDING);
        assertThat(monthly.note()).contains("monthly");
    }

    @Test
    void chargebacksAndDuplicatesAreNeverRefunded() {
        assertThat(RefundPolicy.decide(invoice(1, "99.00", "annual", true), TODAY, false).status()).isEqualTo(Refund.REJECTED);
        assertThat(RefundPolicy.decide(invoice(1, "99.00", "annual", false), TODAY, true).status()).isEqualTo(Refund.REJECTED);
    }
}
