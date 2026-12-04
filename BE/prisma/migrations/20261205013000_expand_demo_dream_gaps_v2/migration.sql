-- CreateTable
CREATE TABLE "dream_gap_reasons" (
    "code" VARCHAR(20) NOT NULL,
    "label" VARCHAR(30) NOT NULL,
    "description" VARCHAR(200) NOT NULL,
    "needs_node_update" BOOLEAN NOT NULL DEFAULT false,
    "sort_order" INTEGER NOT NULL DEFAULT 0,

    CONSTRAINT "PK_DREAM_GAP_REASONS" PRIMARY KEY ("code")
);

-- Seed master table before adding FK so existing demo_dream_gaps rows remain valid on migrate deploy
INSERT INTO "dream_gap_reasons" ("code", "label", "description", "needs_node_update", "sort_order")
VALUES
    ('ok', '정상 매칭', '기존 노드의 해석으로 장면을 충분히 설명할 수 있는 일반 분석 데이터', false, 1),
    ('no_match', '노드 미매칭', '매칭된 노드가 없어 대표 태그로 대체한 장면', true, 2),
    ('context_mismatch', '맥락 불일치', '유사 노드는 매칭됐지만 이 꿈의 맥락에서는 뜻이 다른 장면', true, 3),
    ('underexplained', '설명 부족', '노드의 뜻은 맞지만 해석을 바꿀 중요한 상황이 빠진 장면', true, 4),
    ('new_word', '신조어/새 문화', '신조어나 새로운 문화의 대상이 중심이라 사전 추가가 필요한 장면', true, 5)
ON CONFLICT ("code") DO NOTHING;

-- AlterTable: add new array and night-routine connection columns first
ALTER TABLE "demo_dream_gaps"
ADD COLUMN     "action_words" VARCHAR(8)[] DEFAULT ARRAY[]::VARCHAR(8)[],
ADD COLUMN     "emotions" VARCHAR(10)[] DEFAULT ARRAY[]::VARCHAR(10)[],
ADD COLUMN     "life_domain" VARCHAR(20),
ADD COLUMN     "mind_state" VARCHAR(20),
ADD COLUMN     "object_words" VARCHAR(8)[] DEFAULT ARRAY[]::VARCHAR(8)[],
ADD COLUMN     "person_types" VARCHAR(20)[] DEFAULT ARRAY[]::VARCHAR(20)[],
ADD COLUMN     "unknown_words" VARCHAR(12)[] DEFAULT ARRAY[]::VARCHAR(12)[],
ALTER COLUMN "context_words" SET DEFAULT ARRAY[]::VARCHAR(8)[];

-- Backfill existing rows without data loss
UPDATE "demo_dream_gaps"
SET
    "object_words" = CASE WHEN "object_word" IS NOT NULL THEN ARRAY["object_word"] ELSE ARRAY[]::VARCHAR(8)[] END,
    "action_words" = CASE WHEN "action_word" IS NOT NULL THEN ARRAY["action_word"] ELSE ARRAY[]::VARCHAR(8)[] END,
    "person_types" = CASE WHEN "person_type" IS NOT NULL THEN ARRAY["person_type"] ELSE ARRAY[]::VARCHAR(20)[] END,
    "emotions" = CASE WHEN "emotion" IS NOT NULL THEN ARRAY["emotion"] ELSE ARRAY[]::VARCHAR(10)[] END,
    "context_words" = COALESCE("context_words", ARRAY[]::VARCHAR(8)[]);

-- Drop legacy single-value columns after backfill
ALTER TABLE "demo_dream_gaps"
DROP COLUMN "action_word",
DROP COLUMN "emotion",
DROP COLUMN "object_word",
DROP COLUMN "person_type";

-- CreateIndex
CREATE INDEX "IDX_DEMO_DREAM_GAPS_REASON" ON "demo_dream_gaps"("reason");

-- AddForeignKey
ALTER TABLE "demo_dream_gaps" ADD CONSTRAINT "FK_DEMO_DREAM_GAPS_REASON" FOREIGN KEY ("reason") REFERENCES "dream_gap_reasons"("code") ON DELETE RESTRICT ON UPDATE CASCADE;
