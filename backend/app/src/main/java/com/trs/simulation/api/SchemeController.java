package com.trs.simulation.api;

import com.trs.simulation.runtime.SchemeComparisonService;
import com.trs.simulation.runtime.SchemeValidationService;
import java.util.List;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Provides explicit confirmation and an independent, read-only business comparison. @author czhcc-trsdsj\czhcc */
@RestController
@RequestMapping("/api/runs")
public class SchemeController {
    private final SchemeValidationService validation;
    private final SchemeComparisonService comparison;

    /** Injects existing-run scheme services. @author czhcc-trsdsj\czhcc */
    public SchemeController(SchemeValidationService validation, SchemeComparisonService comparison) {
        this.validation = validation;
        this.comparison = comparison;
    }

    /** Previews currently authorized verification choices for a recorded candidate. @author czhcc-trsdsj\czhcc */
    @GetMapping("/{id}/scheme-validation")
    public SchemeValidationService.Proposal proposal(
            @PathVariable String id, @RequestParam long sequence, @RequestParam String candidate) {
        return validation.preview(id, sequence, candidate);
    }

    /** Confirms exactly one selected intervention against a separate control. @author czhcc-trsdsj\czhcc */
    @PostMapping("/{id}/scheme-validation")
    public SchemeValidationService.Pair confirm(
            @PathVariable String id,
            @RequestHeader("Idempotency-Key") String key,
            @RequestBody SchemeValidationService.Confirmation input) {
        return validation.confirm(id, key, input);
    }

    /** Compares only the actual runs explicitly chosen by the caller. @author czhcc-trsdsj\czhcc */
    @GetMapping("/business-comparison")
    public ResponseEntity<SchemeComparisonService.Comparison> compare(
            @RequestParam String control,
            @RequestParam List<String> scheme,
            @RequestParam(required = false) String metric,
            @RequestParam(required = false) String group) {
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore())
                .body(comparison.compare(control, scheme, metric, group));
    }
}
