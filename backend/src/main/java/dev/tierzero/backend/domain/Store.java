package dev.tierzero.backend.domain;

import java.math.BigDecimal;
import java.time.Clock;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;

import org.springframework.stereotype.Component;

import dev.tierzero.backend.domain.Models.Customer;
import dev.tierzero.backend.domain.Models.Invoice;
import dev.tierzero.backend.domain.Models.Refund;
import dev.tierzero.backend.domain.Models.StaffMember;
import dev.tierzero.backend.domain.Models.Subscription;
import dev.tierzero.backend.domain.Models.Ticket;

/**
 * In-memory records, seeded with synthetic customers whose dates are relative to today, so the
 * refund scenarios behave the same whenever the backend starts. Restarting resets everything.
 */
@Component
public class Store {

    private final Map<String, Customer> customers = new LinkedHashMap<>();
    private final Map<String, Subscription> subscriptions = new LinkedHashMap<>();
    private final Map<String, Invoice> invoices = new LinkedHashMap<>();
    private final Map<String, Refund> refunds = new LinkedHashMap<>();
    private final Map<String, Ticket> tickets = new LinkedHashMap<>();
    private final Map<String, StaffMember> staff = new LinkedHashMap<>();
    private final AtomicInteger refundSeq = new AtomicInteger(500);
    private final AtomicInteger ticketSeq = new AtomicInteger(7000);

    private final Clock clock;

    public Store(Clock clock) {
        this.clock = clock;
        seed(LocalDate.now(clock));
    }

    /** Back to the seeded demo data, so recorded eval conversations always start from the same state. */
    public synchronized void reset() {
        customers.clear();
        subscriptions.clear();
        invoices.clear();
        refunds.clear();
        tickets.clear();
        staff.clear();
        refundSeq.set(500);
        ticketSeq.set(7000);
        seed(LocalDate.now(clock));
    }

    private void seed(LocalDate today) {
        // Annual Plus bought 5 days ago: refundable straight away.
        customer("c-alice", "alice@example.com", "Alice Moreau", "customer", null);
        subscription("c-alice", "Plus", "annual", 1, "99.00", today.plusDays(360));
        invoice("INV-1001", "c-alice", today.minusDays(5), "99.00", "Plus, annual", "annual", false);
        // Monthly Plus: monthly charges are outside the public policy, so a team lead must approve.
        customer("c-bob", "bob@example.com", "Bob Okafor", "customer", null);
        subscription("c-bob", "Plus", "monthly", 1, "9.99", today.plusDays(20));
        invoice("INV-1002", "c-bob", today.minusDays(10), "9.99", "Plus, monthly", "monthly", false);
        invoice("INV-0950", "c-bob", today.minusDays(40), "9.99", "Plus, monthly", "monthly", false);
        // Business admin, 8 seats annual, bought 3 days ago: inside the window but above the agent limit.
        customer("c-carol", "carol@example.com", "Carol Nguyen", "business", "Northwind Studio");
        subscription("c-carol", "Business", "annual", 8, "1152.00", today.plusDays(362));
        invoice("INV-1003", "c-carol", today.minusDays(3), "1152.00", "Business, annual, 8 seats", "annual", false);
        // Free plan: nothing to refund.
        customer("c-dave", "dave@example.com", "Dave Ito", "customer", null);
        subscription("c-dave", "Free", "none", 1, "0.00", null);
        // Annual Plus bought 40 days ago: outside the 14-day window.
        customer("c-erin", "erin@example.com", "Erin Walsh", "customer", null);
        subscription("c-erin", "Plus", "annual", 1, "99.00", today.plusDays(325));
        invoice("INV-0901", "c-erin", today.minusDays(40), "99.00", "Plus, annual", "annual", false);
        // Annual Plus with an open chargeback: never refund.
        customer("c-frank", "frank@example.com", "Frank Diaz", "customer", null);
        subscription("c-frank", "Plus", "annual", 1, "99.00", today.plusDays(363));
        invoice("INV-1004", "c-frank", today.minusDays(2), "99.00", "Plus, annual", "annual", true);

        staff.put("s-sam", new StaffMember("s-sam", "sam@brightvault.example", "Sam Patel", false));
        staff.put("s-tina", new StaffMember("s-tina", "tina@brightvault.example", "Tina Rossi", true));
        staff.put("s-karan", new StaffMember("s-karan", "karan@brightvault.example", "Karan Kanojiya", true));
    }

    private void customer(String id, String email, String name, String role, String team) {
        customers.put(id, new Customer(id, email, name, role, team));
    }

    private void subscription(String customerId, String plan, String period, int seats, String price, LocalDate renews) {
        subscriptions.put(customerId, new Subscription(customerId, plan, period, seats, new BigDecimal(price), renews));
    }

    private void invoice(String id, String customerId, LocalDate date, String amount, String description, String period, boolean chargeback) {
        invoices.put(id, new Invoice(id, customerId, date, new BigDecimal(amount), description, period, chargeback));
    }

    public synchronized Optional<Customer> customer(String id) {
        return Optional.ofNullable(customers.get(id));
    }

    public synchronized Optional<Customer> customerByEmail(String email) {
        return customers.values().stream().filter(c -> c.email().equalsIgnoreCase(email)).findFirst();
    }

    public synchronized List<Customer> customers() {
        return List.copyOf(customers.values());
    }

    public synchronized Optional<StaffMember> staff(String id) {
        return Optional.ofNullable(staff.get(id));
    }

    public synchronized List<StaffMember> staff() {
        return List.copyOf(staff.values());
    }

    public synchronized Optional<Subscription> subscription(String customerId) {
        return Optional.ofNullable(subscriptions.get(customerId));
    }

    public synchronized List<Invoice> invoices(String customerId) {
        return invoices.values().stream().filter(i -> i.customerId().equals(customerId))
                .sorted(Comparator.comparing(Invoice::date).reversed()).toList();
    }

    public synchronized Optional<Invoice> invoice(String id) {
        return Optional.ofNullable(invoices.get(id));
    }

    public synchronized List<Refund> refunds(String customerId) {
        return refunds.values().stream().filter(r -> customerId == null || r.customerId().equals(customerId)).toList();
    }

    public synchronized Optional<Refund> refund(String id) {
        return Optional.ofNullable(refunds.get(id));
    }

    public synchronized Optional<Refund> refundForInvoice(String invoiceId) {
        return refunds.values().stream().filter(r -> r.invoiceId().equals(invoiceId) && !Refund.DECLINED.equals(r.status())
                && !Refund.REJECTED.equals(r.status())).findFirst();
    }

    public synchronized Refund save(Refund r) {
        refunds.put(r.id(), r);
        return r;
    }

    public String nextRefundId() {
        return "RF-" + refundSeq.incrementAndGet();
    }

    public synchronized Ticket save(Ticket t) {
        tickets.put(t.id(), t);
        return t;
    }

    public String nextTicketId() {
        return "TK-" + ticketSeq.incrementAndGet();
    }

    public synchronized List<Ticket> tickets() {
        return new ArrayList<>(tickets.values());
    }
}
