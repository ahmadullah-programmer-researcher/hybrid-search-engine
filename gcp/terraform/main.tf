terraform {
  required_version = ">= 1.6.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_container_cluster" "primary" {
  name     = "smart-search-gke"
  location = var.region

  enable_autopilot = true
  deletion_protection = true

  release_channel {
    channel = "REGULAR"
  }
}

resource "google_sql_database_instance" "postgres" {
  name             = "smart-search-pg-16"
  database_version = "POSTGRES_16"
  region           = var.region
  deletion_protection = true

  settings {
    tier = "db-custom-2-7680"
    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
    }
  }
}

resource "google_sql_database" "db" {
  name     = "smart_search"
  instance = google_sql_database_instance.postgres.name
}
