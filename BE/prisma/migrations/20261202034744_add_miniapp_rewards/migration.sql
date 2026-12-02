-- CreateTable
CREATE TABLE "miniapp_rewards" (
    "miniapp_reward_id" BIGSERIAL NOT NULL,
    "miniapp_user_id" BIGINT NOT NULL,
    "claim_key" VARCHAR(60) NOT NULL,
    "kind" VARCHAR(10) NOT NULL,
    "amount" INTEGER NOT NULL,
    "status" VARCHAR(10) NOT NULL DEFAULT 'PENDING',
    "grant_key" VARCHAR(100),
    "grant_key_at" TIMESTAMPTZ(6),
    "error_code" VARCHAR(20),
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "PK_MINIAPP_REWARDS" PRIMARY KEY ("miniapp_reward_id")
);

-- CreateIndex
CREATE UNIQUE INDEX "UQ_MINIAPP_REWARDS_CLAIM_KEY" ON "miniapp_rewards"("claim_key");

-- AddForeignKey
ALTER TABLE "miniapp_rewards" ADD CONSTRAINT "FK_MINIAPP_REWARDS_USER" FOREIGN KEY ("miniapp_user_id") REFERENCES "miniapp_users"("miniapp_user_id") ON DELETE CASCADE ON UPDATE NO ACTION;
