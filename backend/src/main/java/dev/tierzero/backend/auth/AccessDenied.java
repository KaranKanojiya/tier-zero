package dev.tierzero.backend.auth;

/** The caller may not do this. The message is safe to show to the model and the user. */
public class AccessDenied extends RuntimeException {

    public AccessDenied(String message) {
        super(message);
    }
}
