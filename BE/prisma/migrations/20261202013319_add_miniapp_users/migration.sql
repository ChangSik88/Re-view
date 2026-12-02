-- CreateTable
CREATE TABLE "miniapp_users" (
    "miniapp_user_id" BIGSERIAL NOT NULL,
    "anon_key" VARCHAR(100) NOT NULL,
    "first_seen" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "last_seen" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "PK_MINIAPP_USERS" PRIMARY KEY ("miniapp_user_id")
);

-- CreateIndex
CREATE UNIQUE INDEX "UQ_MINIAPP_USERS_ANON_KEY" ON "miniapp_users"("anon_key");
