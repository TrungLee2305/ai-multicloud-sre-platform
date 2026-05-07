resource "alicloud_cs_managed_kubernetes" "main" {
  name_prefix         = var.cluster_name
  cluster_spec        = "ack.pro.small"
  kubernetes_version  = var.kubernetes_version
  new_nat_gateway     = false
  pod_cidr            = "172.20.0.0/16"
  service_cidr        = "172.21.0.0/20"
  slb_internet_enabled = false

  worker_vswitch_ids = var.vswitch_ids

  addons {
    name = "flannel"
  }

  addons {
    name   = "arms-prometheus"
    config = "{}"
  }

  addons {
    name = "logtail-ds"
    config = jsonencode({
      IngressDashboardEnabled = "true"
      sls_project_name        = var.sls_project_name
    })
  }

  tags = var.tags
}

resource "alicloud_cs_kubernetes_node_pool" "general" {
  cluster_id    = alicloud_cs_managed_kubernetes.main.id
  name          = "general"
  vswitch_ids   = var.vswitch_ids
  instance_types = ["ecs.g6.xlarge"]

  system_disk_category = "cloud_essd"
  system_disk_size     = 120

  scaling_config {
    min_size = 2
    max_size = 10
  }

  labels {
    key   = "role"
    value = "general"
  }
}
