package dev.tierzero.backend.mcp;

import java.util.Map;

import org.springframework.ai.mcp.server.webmvc.transport.WebMvcStreamableServerTransportProvider;
import org.springframework.ai.tool.ToolCallbackProvider;
import org.springframework.ai.tool.method.MethodToolCallbackProvider;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpHeaders;

import io.modelcontextprotocol.common.McpTransportContext;
import io.modelcontextprotocol.json.jackson3.JacksonMcpJsonMapper;
import tools.jackson.databind.json.JsonMapper;

@Configuration
public class McpConfig {

    public static final String AUTHORIZATION = "authorization";

    /**
     * Replaces the auto-configured transport to copy each request's Authorization header into the
     * MCP transport context, where the tools read it to find out who is calling.
     */
    @Bean
    WebMvcStreamableServerTransportProvider webMvcStreamableServerTransportProvider(JsonMapper jsonMapper) {
        return WebMvcStreamableServerTransportProvider.builder()
                .jsonMapper(new JacksonMcpJsonMapper(jsonMapper))
                .mcpEndpoint("/mcp")
                .contextExtractor(request -> {
                    String header = request.headers().firstHeader(HttpHeaders.AUTHORIZATION);
                    return McpTransportContext.create(Map.of(AUTHORIZATION, header == null ? "" : header));
                })
                .build();
    }

    @Bean
    ToolCallbackProvider supportToolCallbacks(SupportTools tools) {
        return MethodToolCallbackProvider.builder().toolObjects(tools).build();
    }
}
