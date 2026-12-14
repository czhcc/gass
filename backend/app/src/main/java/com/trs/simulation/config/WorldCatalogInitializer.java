package com.trs.simulation.config;

import com.trs.simulation.world.WorldService;
import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.stereotype.Component;

/** Seeds two reusable demo worlds after schema migrations without creating duplicates. @author czhcc-trsdsj\codexsandboxoffline */
@Component
public class WorldCatalogInitializer implements SmartInitializingSingleton {
    private final WorldService worlds;

    /** Receives the world catalog. @author czhcc-trsdsj\codexsandboxoffline */
    public WorldCatalogInitializer(WorldService worlds) {
        this.worlds = worlds;
    }

    /** 在 Web 服务接收预检事务前完成初始化，避免持有世界锁等待唯一的 SQLite 连接。 @author czhcc-trsdsj\codexsandboxoffline */
    @Override
    public void afterSingletonsInstantiated() {
        worlds.example("information");
        worlds.example("bank");
    }
}
