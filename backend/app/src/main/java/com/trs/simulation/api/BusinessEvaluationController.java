package com.trs.simulation.api;

import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.runtime.BusinessEvaluationService;
import com.trs.simulation.runtime.BusinessEvaluationService.Draft;
import com.trs.simulation.runtime.BusinessEvaluationService.Result;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Authenticated evaluation configuration and read-only scenario observations. @author czhcc-trsdsj\czhcc */
@RestController
@RequestMapping("/api")
public class BusinessEvaluationController {
    private final BusinessEvaluationService evaluations;

    /** Injects the evaluation reader and publisher. @author czhcc-trsdsj\czhcc */
    public BusinessEvaluationController(BusinessEvaluationService evaluations) {
        this.evaluations = evaluations;
    }

    /** Gets the editable evaluation and current authorized choices. @author czhcc-trsdsj\czhcc */
    @GetMapping("/scenarios/{id}/business-evaluation")
    public ResponseEntity<Draft> configuration(@PathVariable String id) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(evaluations.configuration(id));
    }

    /** Validates an editable proposal without publishing a revision. @author czhcc-trsdsj\czhcc */
    @PostMapping("/scenarios/{id}/business-evaluation/preview")
    public Draft preview(@PathVariable String id, @RequestBody EvaluationContract draft) {
        return evaluations.preview(id, draft);
    }

    /** Explicitly confirms a revision for new runs of the scenario. @author czhcc-trsdsj\czhcc */
    @PutMapping("/scenarios/{id}/business-evaluation")
    public Draft confirm(@PathVariable String id, @RequestBody EvaluationContract draft) {
        return evaluations.confirm(id, draft);
    }

    /** Observes a run or a requested historical position, with no writes to the run. @author czhcc-trsdsj\czhcc */
    @GetMapping("/runs/{id}/business-evaluation")
    public ResponseEntity<Result> read(
            @PathVariable String id,
            @RequestParam(required = false) Long sequence,
            @RequestParam(required = false) Long version) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(evaluations.read(id, sequence, version));
    }
}
