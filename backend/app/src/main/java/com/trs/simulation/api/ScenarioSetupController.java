package com.trs.simulation.api;

import com.trs.simulation.SimulationTypes.Outcome;
import com.trs.simulation.SimulationTypes.Run;
import com.trs.simulation.rule.RuleEvaluation;
import com.trs.simulation.runtime.BusinessObjectiveService;
import com.trs.simulation.runtime.ScenarioSetup;
import com.trs.simulation.runtime.ScenarioSetup.Draft;
import com.trs.simulation.runtime.ScenarioSetup.Trial;
import java.util.List;
import java.util.Map;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** 认证后的场景编排入口。 @author agent */
@RestController
@RequestMapping("/api/setups")
public class ScenarioSetupController {
    private final ScenarioSetup service;

    ScenarioSetupController(ScenarioSetup service) {
        this.service = service;
    }

    /** 加载初始模板。 @author agent */
    @GetMapping("/template")
    public Draft template() {
        return service.template();
    }
    /** 获取指定场景副本。 @author agent */
    @GetMapping("/template/{key}")
    public Draft template(@PathVariable String key) {
        return service.template(key);
    }
    /** 只读关系发现和预检。 @author agent */
    @GetMapping("/{id}/candidates")
    public ResponseEntity<List<ScenarioSetup.Option>> candidates(@PathVariable String id) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.candidates(id));
    }
    /** 校验完整草稿。 @author agent */
    @PostMapping("/validate")
    public Map<String, Boolean> validate(@RequestBody Draft draft) {
        service.validate(draft);
        return Map.of("valid", true);
    }
    /** 在副本试算动作。 @author agent */
    @PostMapping("/trial")
    public Outcome trial(@RequestBody Trial trial) {
        return service.trial(trial);
    }
    /** 预览事件的规则目标与延迟。 @author agent */
    @PostMapping("/rule-preview")
    public List<RuleEvaluation.Plan> previewRule(@RequestBody ScenarioSetup.RuleTrial trial) {
        return service.previewRule(trial);
    }
    /** 使用既有业务语言解释器生成目标草案。 @author agent */
    @PostMapping("/objective")
    public BusinessObjectiveService.Proposal objective(@RequestBody Draft draft) {
        return service.propose(draft);
    }
    /** 确认并创建暂停运行。 @author agent */
    @PostMapping
    public Run create(@RequestBody Draft draft, @RequestHeader("Idempotency-Key") String key) {
        return service.create(draft, key);
    }
    /** 复制运行初态。 @author agent */
    @GetMapping("/{id}/copy")
    public ResponseEntity<Draft> copy(@PathVariable String id) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.copy(id));
    }
    /** 获取布局和绑定索引。 @author agent */
    @GetMapping("/{id}")
    public ResponseEntity<Map<String, Object>> summary(@PathVariable String id) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.summary(id));
    }
}
