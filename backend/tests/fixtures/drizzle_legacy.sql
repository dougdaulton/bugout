-- The schema drizzle-kit push created from db/schema.ts (Next.js app, v0.1),
-- plus a little fictional data, so the migration test starts where production is.
CREATE TYPE "public"."role" AS ENUM('admin', 'member');
CREATE TYPE "public"."landmark_kind" AS ENUM('home', 'rally', 'person', 'place');
CREATE TABLE "users" (
  "id" text PRIMARY KEY NOT NULL,
  "name" text,
  "email" text,
  "email_verified" timestamp,
  "image" text,
  "role" "role" DEFAULT 'member' NOT NULL,
  "created_at" timestamp DEFAULT now() NOT NULL,
  CONSTRAINT "users_email_unique" UNIQUE("email")
);
CREATE TABLE "accounts" (
  "user_id" text NOT NULL,
  "type" text NOT NULL,
  "provider" text NOT NULL,
  "provider_account_id" text NOT NULL,
  "refresh_token" text,
  "access_token" text,
  "expires_at" integer,
  "token_type" text,
  "scope" text,
  "id_token" text,
  "session_state" text,
  CONSTRAINT "accounts_provider_provider_account_id_pk" PRIMARY KEY("provider","provider_account_id")
);
CREATE TABLE "sessions" (
  "session_token" text PRIMARY KEY NOT NULL,
  "user_id" text NOT NULL,
  "expires" timestamp NOT NULL
);
CREATE TABLE "verification_tokens" (
  "identifier" text NOT NULL,
  "token" text NOT NULL,
  "expires" timestamp NOT NULL,
  CONSTRAINT "verification_tokens_identifier_token_pk" PRIMARY KEY("identifier","token")
);
CREATE TABLE "invites" (
  "id" text PRIMARY KEY NOT NULL,
  "email" text NOT NULL,
  "invited_by" text,
  "accepted_at" timestamp,
  "accepted_by_user_id" text,
  "created_at" timestamp DEFAULT now() NOT NULL
);
CREATE TABLE "landmarks" (
  "id" text PRIMARY KEY NOT NULL,
  "user_id" text NOT NULL,
  "name" text NOT NULL,
  "kind" "landmark_kind" DEFAULT 'place' NOT NULL,
  "lat" double precision NOT NULL,
  "lng" double precision NOT NULL,
  "notes" text,
  "shared" boolean DEFAULT false NOT NULL,
  "created_at" timestamp DEFAULT now() NOT NULL,
  "updated_at" timestamp DEFAULT now() NOT NULL
);
ALTER TABLE "accounts" ADD CONSTRAINT "accounts_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "sessions" ADD CONSTRAINT "sessions_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "invites" ADD CONSTRAINT "invites_invited_by_users_id_fk" FOREIGN KEY ("invited_by") REFERENCES "public"."users"("id") ON DELETE set null ON UPDATE no action;
ALTER TABLE "invites" ADD CONSTRAINT "invites_accepted_by_user_id_users_id_fk" FOREIGN KEY ("accepted_by_user_id") REFERENCES "public"."users"("id") ON DELETE set null ON UPDATE no action;
ALTER TABLE "landmarks" ADD CONSTRAINT "landmarks_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;

INSERT INTO users (id, name, email, role, created_at) VALUES
  ('8b1c2f0e-0000-4000-8000-000000000001', 'Pat Example', 'pat@example.com', 'admin', '2026-07-01 12:00:00'),
  ('8b1c2f0e-0000-4000-8000-000000000002', 'Lee Example', 'lee@example.com', 'member', '2026-07-02 12:00:00');
INSERT INTO landmarks (id, user_id, name, kind, lat, lng, shared, created_at, updated_at) VALUES
  ('a0000000-0000-4000-8000-000000000001', '8b1c2f0e-0000-4000-8000-000000000001', 'Home', 'home', 47.66, -117.43, false, '2026-07-03 08:00:00', '2026-07-03 08:00:00'),
  ('a0000000-0000-4000-8000-000000000002', '8b1c2f0e-0000-4000-8000-000000000001', 'County EOC', 'place', 47.67, -117.40, true, '2026-07-03 09:00:00', '2026-07-03 09:00:00'),
  ('a0000000-0000-4000-8000-000000000003', '8b1c2f0e-0000-4000-8000-000000000002', 'Rally', 'rally', 47.70, -117.30, false, '2026-07-04 09:00:00', '2026-07-04 09:00:00');
INSERT INTO invites (id, email, invited_by, created_at) VALUES
  ('b0000000-0000-4000-8000-000000000001', 'sam@example.com', '8b1c2f0e-0000-4000-8000-000000000001', '2026-07-05 09:00:00');
INSERT INTO sessions (session_token, user_id, expires) VALUES ('legacy-token', '8b1c2f0e-0000-4000-8000-000000000002', '2027-01-01 00:00:00');
