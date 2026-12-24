-- CreateTable
CREATE TABLE "cron_runs" (
    "planned_at" TIMESTAMPTZ(6) NOT NULL,
    "status" INTEGER NOT NULL,
    "http_status" INTEGER,
    "duration_ms" INTEGER NOT NULL,

    CONSTRAINT "PK_CRON_RUNS" PRIMARY KEY ("planned_at")
);
