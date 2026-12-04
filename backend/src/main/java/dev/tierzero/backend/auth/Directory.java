package dev.tierzero.backend.auth;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

import org.springframework.stereotype.Component;

import dev.tierzero.backend.domain.Store;

/** Maps people to their role and the scopes that role gets. */
@Component
public class Directory {

    public static final List<String> CUSTOMER_SCOPES = List.of("account:read", "billing:read", "refunds:request", "tickets:write");
    public static final List<String> BUSINESS_EXTRA = List.of("team:read");
    public static final List<String> STAFF_SCOPES = List.of("staff:read", "tickets:write");
    public static final List<String> LEAD_EXTRA = List.of("refunds:approve");

    private final Store store;

    public Directory(Store store) {
        this.store = store;
    }

    /** Look up a demo user by the part of their email before the @, e.g. "alice" or "tina". */
    public Optional<Caller> byUsername(String username) {
        if (username == null || !username.matches("[a-z]{2,20}")) {
            return Optional.empty();
        }
        Optional<Caller> customer = store.customers().stream().filter(c -> c.email().startsWith(username + "@")).findFirst()
                .map(c -> {
                    Set<String> scopes = new LinkedHashSet<>(CUSTOMER_SCOPES);
                    if ("business".equals(c.role())) {
                        scopes.addAll(BUSINESS_EXTRA);
                    }
                    return new Caller(c.id(), c.email(), c.name(), c.role(), Set.copyOf(scopes));
                });
        if (customer.isPresent()) {
            return customer;
        }
        return store.staff().stream().filter(s -> s.email().startsWith(username + "@")).findFirst().map(s -> {
            Set<String> scopes = new LinkedHashSet<>(STAFF_SCOPES);
            if (s.teamLead()) {
                scopes.addAll(LEAD_EXTRA);
            }
            return new Caller(s.id(), s.email(), s.name(), "staff", Set.copyOf(scopes));
        });
    }
}
