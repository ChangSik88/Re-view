-- CreateTable
CREATE TABLE "miniapp_cards" (
    "miniapp_card_id" BIGSERIAL NOT NULL,
    "miniapp_user_id" BIGINT NOT NULL,
    "tag" VARCHAR(20) NOT NULL,
    "acquired_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "PK_MINIAPP_CARDS" PRIMARY KEY ("miniapp_card_id")
);

-- CreateIndex
CREATE UNIQUE INDEX "UQ_MINIAPP_CARDS_USER_TAG" ON "miniapp_cards"("miniapp_user_id", "tag");

-- AddForeignKey
ALTER TABLE "miniapp_cards" ADD CONSTRAINT "FK_MINIAPP_CARDS_USER" FOREIGN KEY ("miniapp_user_id") REFERENCES "miniapp_users"("miniapp_user_id") ON DELETE CASCADE ON UPDATE NO ACTION;
