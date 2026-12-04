package dev.tierzero.backend;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

@ConfigurationProperties("tierzero")
public record TierZeroProperties(String jwtSecret, @DefaultValue("60") int tokenTtlMinutes, @DefaultValue("false") boolean demoLogin) {
}
