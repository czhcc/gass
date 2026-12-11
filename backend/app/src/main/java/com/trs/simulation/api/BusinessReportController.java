package com.trs.simulation.api;

import com.trs.simulation.runtime.BusinessReportService;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Exposes a read-only, permission-sensitive observation of a run. @author czhcc-trsdsj\czhcc */
@RestController
public class BusinessReportController {
    private final BusinessReportService reports;

    /** Uses the authorization-aware report projection. @author czhcc-trsdsj\czhcc */
    public BusinessReportController(BusinessReportService reports) {
        this.reports = reports;
    }

    /** Prevents browser and proxy storage of reports that may be invalidated by revocation. @author czhcc-trsdsj\czhcc */
    @GetMapping("/api/runs/{id}/business-report")
    public ResponseEntity<BusinessReportService.Report> report(
            @PathVariable String id,
            @RequestParam(required = false) Long sequence,
            @RequestParam(required = false) Long version) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(reports.read(id, sequence, version));
    }
}
