package dev.tierzero.backend.mcp;

import java.time.Clock;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

import org.springframework.ai.chat.model.ToolContext;
import org.springframework.ai.mcp.McpToolUtils;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import dev.tierzero.backend.auth.AccessDenied;
import dev.tierzero.backend.auth.Caller;
import dev.tierzero.backend.auth.TokenService;
import dev.tierzero.backend.billing.BillingService;
import dev.tierzero.backend.domain.Models.Customer;
import dev.tierzero.backend.domain.Models.CustomerRefund;
import dev.tierzero.backend.domain.Models.Refund;
import dev.tierzero.backend.domain.Models.Ticket;
import dev.tierzero.backend.domain.Store;

/**
 * The tools the support agent may call. Each one acts as the person in the bearer token:
 * customer tools take no customer id, so a model cannot be talked into reading someone else's
 * account. Staff tools need a staff token. Refund approval is not a tool: a team lead decides.
 */
@Component
public class SupportTools {

    private static final Set<String> CATEGORIES = Set.of("billing", "technical", "account", "security", "other");
    private static final Set<String> SEVERITIES = Set.of("low", "normal", "high", "urgent");

    private final TokenService tokens;
    private final Store store;
    private final BillingService billing;
    private final AuditLog audit;
    private final Clock clock;

    public SupportTools(TokenService tokens, Store store, BillingService billing, AuditLog audit, Clock clock) {
        this.tokens = tokens;
        this.store = store;
        this.billing = billing;
        this.audit = audit;
        this.clock = clock;
    }

    @Tool(description = "The signed-in customer's profile: name, email, role and team.")
    public Map<String, Object> get_my_account(ToolContext ctx) {
        return call(ctx, "get_my_account", "account:read", Map.of(), c -> {
            Customer cu = customerOf(c);
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("name", cu.name());
            out.put("email", cu.email());
            out.put("role", cu.role());
            if (cu.team() != null) {
                out.put("team", cu.team());
            }
            return out;
        });
    }

    @Tool(description = "The signed-in customer's plan: plan name, monthly or annual billing, seats, price and renewal date.")
    public Object get_my_subscription(ToolContext ctx) {
        return call(ctx, "get_my_subscription", "billing:read", Map.of(),
                c -> store.subscription(customerOf(c).id()).orElseThrow(() -> new AccessDenied("no plan on this account")));
    }

    @Tool(description = "The signed-in customer's invoices, newest first, with id, date, amount and billing period.")
    public Object list_my_invoices(ToolContext ctx) {
        return call(ctx, "list_my_invoices", "billing:read", Map.of(), c -> store.invoices(customerOf(c).id()));
    }

    @Tool(description = "Request a refund for one of the signed-in customer's invoices. Only call this after the customer "
            + "has confirmed they want the refund. The billing policy decides: approved, pending_approval (a team lead "
            + "will decide) or rejected, with the reason in note.")
    public CustomerRefund request_refund(@ToolParam(description = "invoice id from list_my_invoices, e.g. INV-1001") String invoice_id,
            @ToolParam(description = "the customer's reason, in a few words") String reason, ToolContext ctx) {
        return call(ctx, "request_refund", "refunds:request", Map.of("invoice_id", String.valueOf(invoice_id), "reason", String.valueOf(reason)),
                c -> billing.requestRefund(customerOf(c).id(), invoice_id, reason, c.subject()).forCustomer());
    }

    @Tool(description = "The signed-in customer's refund requests and their status.")
    public List<CustomerRefund> list_my_refunds(ToolContext ctx) {
        return call(ctx, "list_my_refunds", "billing:read", Map.of(),
                c -> store.refunds(customerOf(c).id()).stream().map(Refund::forCustomer).toList());
    }

    @Tool(description = "Hand the conversation to a human support agent by opening a ticket. Use when you can't answer "
            + "from the help center or the account tools, when the customer asks for a person, or for security, legal or data loss issues.")
    public Ticket create_support_ticket(@ToolParam(description = "what the customer needs and what was already tried") String summary,
            @ToolParam(description = "billing, technical, account, security or other") String category,
            @ToolParam(description = "low, normal, high or urgent") String severity, ToolContext ctx) {
        Map<String, Object> args = Map.of("category", String.valueOf(category), "severity", String.valueOf(severity));
        return call(ctx, "create_support_ticket", "tickets:write", args, c -> {
            if (summary == null || summary.isBlank() || summary.length() > 2000) {
                throw new IllegalArgumentException("summary must be 1-2000 characters");
            }
            String cat = CATEGORIES.contains(category) ? category : "other";
            String sev = SEVERITIES.contains(severity) ? severity : "normal";
            String customerId = c.isStaff() ? null : customerOf(c).id();
            return store.save(new Ticket(store.nextTicketId(), customerId, summary.strip(), cat, sev, c.subject(), clock.instant()));
        });
    }

    @Tool(description = "Staff only: look up a customer by email, with their plan and invoices.")
    public Map<String, Object> staff_lookup_customer(@ToolParam(description = "customer email address") String email, ToolContext ctx) {
        return call(ctx, "staff_lookup_customer", "staff:read", Map.of("email", String.valueOf(email)), c -> {
            Customer cu = store.customerByEmail(email == null ? "" : email.strip()).orElseThrow(() -> new AccessDenied("no customer " + email));
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("customer", cu);
            out.put("subscription", store.subscription(cu.id()).orElse(null));
            out.put("invoices", store.invoices(cu.id()));
            out.put("refunds", store.refunds(cu.id()));
            return out;
        });
    }

    @Tool(description = "Staff only: refund requests waiting for a team lead's decision.")
    public List<Refund> staff_list_pending_refunds(ToolContext ctx) {
        return call(ctx, "staff_list_pending_refunds", "staff:read", Map.of(),
                c -> store.refunds(null).stream().filter(r -> Refund.PENDING.equals(r.status())).toList());
    }

    // ── identity, scopes and audit for every call ─────────────────────────────

    private <T> T call(ToolContext ctx, String tool, String scope, Map<String, Object> args, Function<Caller, T> body) {
        Caller caller;
        try {
            caller = caller(ctx);
        } catch (AccessDenied e) {
            audit.record("unknown", tool, args, "denied", e.getMessage());
            throw e;
        }
        try {
            T result = body.apply(caller.require(scope));
            audit.record(caller.subject(), tool, args, "ok", null);
            return result;
        } catch (AccessDenied e) {
            audit.record(caller.subject(), tool, args, "denied", e.getMessage());
            throw e;
        } catch (RuntimeException e) {
            audit.record(caller.subject(), tool, args, "error", e.getMessage());
            throw e;
        }
    }

    /** The verified caller for this MCP request, from the Authorization header copied in by {@link McpConfig}. */
    protected Caller caller(ToolContext ctx) {
        String header = McpToolUtils.getMcpExchange(ctx)
                .map(ex -> ex.transportContext().get(McpConfig.AUTHORIZATION))
                .map(Object::toString)
                .orElse("");
        return tokens.verify(header);
    }

    private Customer customerOf(Caller c) {
        if (c.isStaff()) {
            throw new AccessDenied("this tool works on the signed-in customer's own account; staff use the staff_ tools");
        }
        return store.customer(c.subject()).orElseThrow(() -> new AccessDenied("account not found"));
    }
}
