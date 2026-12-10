package com.trs.simulation.api;

import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.runtime.BusinessObjectiveService;
import com.trs.simulation.runtime.BusinessObjectiveService.Confirmation;
import com.trs.simulation.runtime.BusinessObjectiveService.Proposal;
import com.trs.simulation.runtime.BusinessObjectiveService.Request;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Runs the authenticated business objective flow on the existing scenario configuration. @author czhcc-trsdsj\czhcc */
@RestController
@RequestMapping("/api/scenario-objectives/business")
public class BusinessObjectiveController {
    private final BusinessObjectiveService service;

    /** Binds the scenario objective service. @author czhcc-trsdsj\czhcc */
    public BusinessObjectiveController(BusinessObjectiveService service) {
        this.service = service;
    }

    /** Proposes a reviewable draft from the original scene goal. @author czhcc-trsdsj\czhcc */
    @PostMapping("/preview")
    public Proposal preview(@RequestBody Request request) {
        return service.preview(request);
    }

    /** Creates a scene with the confirmed evaluation at one transaction boundary. @author czhcc-trsdsj\czhcc */
    @PostMapping("/create")
    public Scenario create(@RequestBody Confirmation request) {
        return service.create(request);
    }
}
