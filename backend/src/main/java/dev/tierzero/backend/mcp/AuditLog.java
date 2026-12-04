package dev.tierzero.backend.mcp;

import java.time.Clock;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;

import org.springframework.stereotype.Component;

/** Every tool call: who, what, with which arguments, and whether it was allowed. Last 1,000 entries. */
@Component
public class AuditLog {

    public record Entry(Instant at, String subject, String tool, Map<String, Object> args, String outcome, String detail) {
    }

    private static final int MAX = 1000;
    private final Deque<Entry> entries = new ArrayDeque<>();
    private final Clock clock;

    public AuditLog(Clock clock) {
        this.clock = clock;
    }

    public synchronized void record(String subject, String tool, Map<String, Object> args, String outcome, String detail) {
        entries.addLast(new Entry(clock.instant(), subject, tool, args, outcome, detail));
        if (entries.size() > MAX) {
            entries.removeFirst();
        }
    }

    public synchronized List<Entry> entries() {
        return new ArrayList<>(entries);
    }
}
