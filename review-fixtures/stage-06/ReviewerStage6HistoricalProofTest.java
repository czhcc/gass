package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.core.json.JsonWriteFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Path;
import java.util.Map;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

/** Binds each frozen case to the current independent historical observations. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage6HistoricalProofTest {

    private static final ObjectMapper JSON = new ObjectMapper();
    private static JsonNode measurements;
    private static JsonNode cases;

    @BeforeAll
    static void readCapturedEvidence() throws IOException {
        measurements = JSON.readTree(Path.of(System.getenv("STAGE6_HISTORICAL_MEASUREMENTS")).toFile());
        var contract = JSON.readTree(Path.of(System.getenv("STAGE6_HISTORICAL_CONTRACT")).toFile());
        for (var definition : contract.path("manifest").path("verification")) {
            if ("STAGE6-REGRESSION-PROOF".equals(definition.path("id").asText())) {
                cases = definition.path("capture").path("proof").path("state").path("cases");
            }
        }
        assertNotNull(cases, "frozen historical cases are missing");
    }

    private void observe(String id) throws IOException {
        var actual = measurements.get(id);
        assertNotNull(actual, "No independently measured observation for " + id);
        var definition = cases.get(id);
        assertNotNull(definition, "frozen case missing: " + id);
        assertTrue(matches(actual, definition.path("expected")), () -> "Observed values differ for " + id + ": " + actual);
        var encoded = JSON.writer().with(JsonWriteFeature.ESCAPE_NON_ASCII).writeValueAsString(Map.of(
                "id", "observed-" + id,
                "suite", definition.path("suite").asText(),
                "case", definition.path("case").asText(),
                "fixture", definition.path("fixture").asText(),
                "values", actual));
        System.out.println("STAGE6_MEASUREMENT " + encoded);
    }

    private static boolean matches(JsonNode value, JsonNode expected) {
        if (value == null) {
            return false;
        }
        if (expected.isObject()) {
            if (!value.isObject()) {
                return false;
            }
            var fields = expected.fields();
            while (fields.hasNext()) {
                var field = fields.next();
                if (!matches(value.get(field.getKey()), field.getValue())) {
                    return false;
                }
            }
            return true;
        }
        if (expected.isArray()) {
            if (!value.isArray() || value.size() != expected.size()) {
                return false;
            }
            for (int index = 0; index < expected.size(); index++) {
                if (!matches(value.get(index), expected.get(index))) {
                    return false;
                }
            }
            return true;
        }
        return expected.equals(value);
    }

    @Test
    void checks_e2e_k_historical_verbatim_natural_language_14() throws IOException {
        observe("e2e-k-historical-verbatim-natural-language-14");
    }

    @Test
    void checks_e2e_k_historical_verbatim_endpoint_domains_6() throws IOException {
        observe("e2e-k-historical-verbatim-endpoint-domains-6");
    }

    @Test
    void checks_e2e_k_historical_verbatim_executed_proof_19() throws IOException {
        observe("e2e-k-historical-verbatim-executed-proof-19");
    }

    @Test
    void checks_e2e_k_external_point_lookup_and_original_global_scope() throws IOException {
        observe("e2e-k-external-point-lookup-and-original-global-scope");
    }

    @Test
    void checks_e2e_o_browser_task_and_approval() throws IOException {
        observe("e2e-o-browser-task-and-approval");
    }

    @Test
    void checks_e2e_o_sse_disconnect() throws IOException {
        observe("e2e-o-sse-disconnect");
    }

    @Test
    void checks_e2e_o_real_jvm_restart() throws IOException {
        observe("e2e-o-real-jvm-restart");
    }

    @Test
    void checks_g_11_observed() throws IOException {
        observe("g-11-observed");
    }

    @Test
    void checks_s6_18_before_enqueue() throws IOException {
        observe("s6-18-before-enqueue");
    }

    @Test
    void checks_s6_18_after_enqueue_before_claim() throws IOException {
        observe("s6-18-after-enqueue-before-claim");
    }

    @Test
    void checks_s6_18_after_claim_before_start() throws IOException {
        observe("s6-18-after-claim-before-start");
    }

    @Test
    void checks_s6_18_no_fault_control() throws IOException {
        observe("s6-18-no-fault-control");
    }

    @Test
    void checks_s6_19_pause_while_reasoning() throws IOException {
        observe("s6-19-pause-while-reasoning");
    }

    @Test
    void checks_s6_19_restart_after_action_before_completion() throws IOException {
        observe("s6-19-restart-after-action-before-completion");
    }

    @Test
    void checks_s6_19_expired_lease_after_cancel() throws IOException {
        observe("s6-19-expired-lease-after-cancel");
    }

    @Test
    void checks_s6_20_approval_after_restart() throws IOException {
        observe("s6-20-approval-after-restart");
    }

    @Test
    void checks_s6_20_reject_after_restart() throws IOException {
        observe("s6-20-reject-after-restart");
    }

    @Test
    void checks_s6_20_expire_after_restart() throws IOException {
        observe("s6-20-expire-after-restart");
    }

    @Test
    void checks_s6_21_fork_before_request() throws IOException {
        observe("s6-21-fork-before-request");
    }

    @Test
    void checks_s6_21_fork_after_request() throws IOException {
        observe("s6-21-fork-after-request");
    }

    @Test
    void checks_s6_21_fork_before_import() throws IOException {
        observe("s6-21-fork-before-import");
    }

    @Test
    void checks_s6_21_fork_after_import() throws IOException {
        observe("s6-21-fork-after-import");
    }

    @Test
    void checks_s6_37_leak_ranking_proof() throws IOException {
        observe("s6-37-leak-ranking-proof");
    }

    @Test
    void checks_s6_37_bank_one_cent_idempotency() throws IOException {
        observe("s6-37-bank-one-cent-idempotency");
    }

    @Test
    void checks_s6_37_reimport_preserves_state() throws IOException {
        observe("s6-37-reimport-preserves-state");
    }

    @Test
    void checks_s6_38_actual_restart_and_no_fault_control() throws IOException {
        observe("s6-38-actual-restart-and-no-fault-control");
    }

    @Test
    void checks_s6_38_sse_reconnect() throws IOException {
        observe("s6-38-sse-reconnect");
    }

    @Test
    void checks_s6_38_stale_unauthorized_and_budget() throws IOException {
        observe("s6-38-stale-unauthorized-and-budget");
    }

    @Test
    void checks_s6_38_historical_regression() throws IOException {
        observe("s6-38-historical-regression");
    }

    @Test
    void checks_stage05_002_non_head_simulated_origin() throws IOException {
        observe("stage05-002-non-head-simulated-origin");
    }

    @Test
    void checks_stage05_002_pending_import_recovery() throws IOException {
        observe("stage05-002-pending-import-recovery");
    }

    @Test
    void checks_stage05_002_historical_read_only() throws IOException {
        observe("stage05-002-historical-read-only");
    }

    @Test
    void checks_stage05_003_natural_language_14() throws IOException {
        observe("stage05-003-natural-language-14");
    }

    @Test
    void checks_stage05_003_endpoint_domain_6() throws IOException {
        observe("stage05-003-endpoint-domain-6");
    }

    @Test
    void checks_stage05_003_executed_proof_19() throws IOException {
        observe("stage05-003-executed-proof-19");
    }

    @Test
    void checks_stage05_003_external_lookup_and_global_scope() throws IOException {
        observe("stage05-003-external-lookup-and-global-scope");
    }
}
