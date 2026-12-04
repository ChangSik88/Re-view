-- CreateTable
CREATE TABLE "demo_dream_gaps" (
    "id" UUID NOT NULL,
    "dream_id" UUID NOT NULL,
    "week_start" DATE NOT NULL,
    "source" VARCHAR(10) NOT NULL,
    "reason" VARCHAR(20) NOT NULL,
    "object_word" VARCHAR(8),
    "action_word" VARCHAR(8),
    "context_words" VARCHAR(8)[],
    "place_word" VARCHAR(8),
    "person_type" VARCHAR(20),
    "emotion" VARCHAR(10),
    "object_node" VARCHAR(50),
    "action_node" VARCHAR(50),
    "tag" VARCHAR(20) NOT NULL,
    "match_path" VARCHAR(20) NOT NULL,

    CONSTRAINT "PK_DEMO_DREAM_GAPS" PRIMARY KEY ("id")
);
