-- AlterTable
ALTER TABLE "demo_dream_gaps" ALTER COLUMN "context_words" SET DEFAULT ARRAY[]::VARCHAR(8)[],
ALTER COLUMN "action_words" SET DEFAULT ARRAY[]::VARCHAR(8)[],
ALTER COLUMN "emotions" SET DEFAULT ARRAY[]::VARCHAR(10)[],
ALTER COLUMN "object_words" SET DEFAULT ARRAY[]::VARCHAR(8)[],
ALTER COLUMN "person_types" SET DEFAULT ARRAY[]::VARCHAR(20)[],
ALTER COLUMN "unknown_words" SET DEFAULT ARRAY[]::VARCHAR(12)[];

-- CreateTable
CREATE TABLE "ai_call_logs" (
    "ai_call_log_id" BIGSERIAL NOT NULL,
    "called_at" TIMESTAMPTZ(6) NOT NULL,
    "source" VARCHAR(20) NOT NULL,
    "outcome" VARCHAR(20) NOT NULL,
    "error_type" VARCHAR(100),
    "total_ms" INTEGER NOT NULL,
    "extract_ms" INTEGER,
    "write_ms" INTEGER,
    "uptime_s" INTEGER NOT NULL,

    CONSTRAINT "PK_AI_CALL_LOGS" PRIMARY KEY ("ai_call_log_id")
);

-- CreateIndex
CREATE INDEX "IDX_AI_CALL_LOGS_CALLED_AT" ON "ai_call_logs"("called_at");
