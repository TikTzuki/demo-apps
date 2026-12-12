SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;
SET default_tablespace = '';
SET default_table_access_method = heap;
CREATE TABLE public.cv_jd_matches (
    id integer NOT NULL,
    cv_id integer NOT NULL,
    jd_id integer NOT NULL,
    match_percentage double precision NOT NULL,
    match_details text NOT NULL,
    matched_items text,
    created_at timestamp without time zone NOT NULL
);
CREATE SEQUENCE public.cv_jd_matches_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.cv_jd_matches_id_seq OWNED BY public.cv_jd_matches.id;
CREATE TABLE public.cv_reviews (
    id integer NOT NULL,
    cv_id integer NOT NULL,
    review_text text NOT NULL,
    strengths text NOT NULL,
    weaknesses text NOT NULL,
    overall_score double precision NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);
CREATE SEQUENCE public.cv_reviews_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.cv_reviews_id_seq OWNED BY public.cv_reviews.id;
CREATE TABLE public.cvs (
    id integer NOT NULL,
    filename character varying(255) NOT NULL,
    original_filename character varying(255) NOT NULL,
    department_id integer NOT NULL,
    uploaded_at timestamp without time zone NOT NULL,
    file_path character varying(500) NOT NULL,
    extracted_text text,
    status character varying(20) NOT NULL,
    status_updated_at timestamp without time zone,
    last_synced_at timestamp without time zone
);
CREATE SEQUENCE public.cvs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.cvs_id_seq OWNED BY public.cvs.id;
CREATE TABLE public.departments (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    created_at timestamp without time zone NOT NULL,
    sheet_id character varying(100),
    last_synced_at timestamp without time zone
);
CREATE SEQUENCE public.departments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.departments_id_seq OWNED BY public.departments.id;
CREATE TABLE public.job_descriptions (
    id integer NOT NULL,
    title character varying(200) NOT NULL,
    description text NOT NULL,
    requirements text NOT NULL,
    department_id integer NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);
CREATE SEQUENCE public.job_descriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.job_descriptions_id_seq OWNED BY public.job_descriptions.id;
ALTER TABLE ONLY public.cv_jd_matches ALTER COLUMN id SET DEFAULT nextval('public.cv_jd_matches_id_seq'::regclass);
ALTER TABLE ONLY public.cv_reviews ALTER COLUMN id SET DEFAULT nextval('public.cv_reviews_id_seq'::regclass);
ALTER TABLE ONLY public.cvs ALTER COLUMN id SET DEFAULT nextval('public.cvs_id_seq'::regclass);
ALTER TABLE ONLY public.departments ALTER COLUMN id SET DEFAULT nextval('public.departments_id_seq'::regclass);
ALTER TABLE ONLY public.job_descriptions ALTER COLUMN id SET DEFAULT nextval('public.job_descriptions_id_seq'::regclass);
INSERT INTO public.cv_jd_matches VALUES (1, 1, 1, 80, '{}', NULL, '2025-01-01 00:00:00');
INSERT INTO public.cvs VALUES (1, 'a.pdf', 'a.pdf', 1, '2025-01-01 00:00:00', '/u/a.pdf', NULL, 'passed', NULL, NULL);
INSERT INTO public.departments VALUES (1, 'Backend', '2025-01-01 00:00:00', NULL, NULL);
INSERT INTO public.job_descriptions VALUES (1, 'Dev', 'd', 'r', 1, '2025-01-01 00:00:00', '2025-01-01 00:00:00');
SELECT pg_catalog.setval('public.cv_jd_matches_id_seq', 10, true);
SELECT pg_catalog.setval('public.cv_reviews_id_seq', 1, false);
SELECT pg_catalog.setval('public.cvs_id_seq', 10, true);
SELECT pg_catalog.setval('public.departments_id_seq', 10, true);
SELECT pg_catalog.setval('public.job_descriptions_id_seq', 10, true);
ALTER TABLE ONLY public.cv_jd_matches
    ADD CONSTRAINT cv_jd_matches_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.cv_reviews
    ADD CONSTRAINT cv_reviews_cv_id_key UNIQUE (cv_id);
ALTER TABLE ONLY public.cv_reviews
    ADD CONSTRAINT cv_reviews_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.cvs
    ADD CONSTRAINT cvs_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_name_key UNIQUE (name);
ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.job_descriptions
    ADD CONSTRAINT job_descriptions_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.cv_jd_matches
    ADD CONSTRAINT uq_cv_jd_match UNIQUE (cv_id, jd_id);
CREATE INDEX ix_cv_jd_matches_id ON public.cv_jd_matches USING btree (id);
CREATE INDEX ix_cv_reviews_id ON public.cv_reviews USING btree (id);
CREATE INDEX ix_cvs_id ON public.cvs USING btree (id);
CREATE INDEX ix_departments_id ON public.departments USING btree (id);
CREATE INDEX ix_job_descriptions_id ON public.job_descriptions USING btree (id);
ALTER TABLE ONLY public.cv_jd_matches
    ADD CONSTRAINT cv_jd_matches_cv_id_fkey FOREIGN KEY (cv_id) REFERENCES public.cvs(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.cv_jd_matches
    ADD CONSTRAINT cv_jd_matches_jd_id_fkey FOREIGN KEY (jd_id) REFERENCES public.job_descriptions(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.cv_reviews
    ADD CONSTRAINT cv_reviews_cv_id_fkey FOREIGN KEY (cv_id) REFERENCES public.cvs(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.cvs
    ADD CONSTRAINT cvs_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.job_descriptions
    ADD CONSTRAINT job_descriptions_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE CASCADE;
