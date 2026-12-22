SELECT
    CASE WHEN :output >= 0 AND :turn_ms > 0
         THEN round(10000.0 * :output / :turn_ms, 0) / 10.0 END AS effectiveTps,
    CASE WHEN :output >= 0 AND :model_ns > 0
         THEN round(100000000000.0 * :output / :model_ns, 0) / 100.0 END AS outputTokensPerSecond,
    CASE WHEN :generated > 0 AND :generation_ms > 0
         THEN round(10000.0 * :generated / :generation_ms, 0) / 10.0 END AS generationTps,
    CASE WHEN :input > 0 AND :cached BETWEEN 0 AND :input
         THEN CASE WHEN 1000.0 * :cached < :input THEN 100.0 * :cached / :input
                   ELSE round(1000.0 * :cached / :input, 0) / 10.0 END END AS cacheHitPercent,
    CASE WHEN :context_used >= 0 AND :context_window > 0
         THEN round(1000.0 * :context_used / :context_window, 0) / 10.0 END AS contextUsagePercent
