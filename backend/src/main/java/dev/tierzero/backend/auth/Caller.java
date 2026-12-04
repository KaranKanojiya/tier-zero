package dev.tierzero.backend.auth;

import java.util.Set;

/**
 * Who is calling, taken from a verified access token.
 *
 * @param subject customer id (c-…) or staff id (s-…)
 * @param role    customer, business or staff
 */
public record Caller(String subject, String email, String name, String role, Set<String> scopes) {

    public Caller require(String scope) {
        if (!scopes.contains(scope)) {
            throw new AccessDenied("this needs the '" + scope + "' permission, which your sign-in does not have");
        }
        return this;
    }

    public boolean isStaff() {
        return "staff".equals(role);
    }
}
