packer {
  required_plugins {
    qemu = {
      source  = "github.com/hashicorp/qemu"
      version = ">= 1.1.0"
    }
  }
}

variable "iso_file" {
  type    = string
  default = "debian-13.8.0-amd64-netinst.iso"
}

variable "iso_checksum" {
  type    = string
  default = "sha256:3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
}


variable "username" {
  type      = string
  sensitive = true
}

variable "password" {
  type      = string
  sensitive = true
}

variable "portal_passwords" {
  type      = string
  sensitive = true
  default   = "{}"
}

source "qemu" "target" {
  iso_url = "${path.root}/offline/iso/${var.iso_file}"
  iso_checksum = var.iso_checksum

  output_directory = var.output_directory != "" ? var.output_directory : "${path.root}/output"
  vm_name = "target.qcow2"
  format = "qcow2"
  disk_size = "20G"
  disk_interface = "virtio"
  net_device = "virtio-net"
  accelerator = "kvm"

  qemuargs = [["-cpu", "host"]]
  cpus = 1 
  memory = 4096 
  headless = true

  http_content = {
    "/preseed.cfg" = templatefile("${abspath(path.root)}/http/preseed.cfg", {
      username = var.username
      password = var.password
    })
  }
  boot_wait = "5s"
  boot_command = [
    "<esc><wait>",
    "/install.amd/vmlinuz initrd=/install.amd/initrd.gz ",
    "auto=true priority=critical ",
    "url=http://{{ .HTTPIP }}:{{ .HTTPPort }}/preseed.cfg ",
    "locale=en_US.UTF-8 keymap=us hostname=target domain=lab ",
    "net.ifnames=0 biosdevname=0 ",
    "--- quiet<enter>",
  ]

  communicator = "ssh"
  ssh_username = var.username
  ssh_password = var.password
  ssh_timeout = "60m"
  shutdown_command = "echo '${var.password}' | sudo -S systemctl poweroff"
}

build {
  sources = ["source.qemu.target"]

  provisioner "shell" {
    inline = [
      "hostname",
       "nproc",
       "free -m",
      "ip -brief addr show eth0",
      "systemctl is-enabled ssh",
      "ping -c 1 127.0.0.1",
    ]
  }

  provisioner "shell" {
    inline = ["mkdir -m 700 /tmp/werkblick && mkdir -p /tmp/werkblick/scripts /tmp/werkblick/rag /tmp/werkblick/portal/static /tmp/werkblick/portal/templates /tmp/werkblick/offline/portal"]
  }

  provisioner "file" {
    source = "${path.root}/rag/"
    destination = "/tmp/werkblick/rag"
  }

  provisioner "file" {
    source = "${path.root}/scripts/01-install-docker.sh"
    destination = "/tmp/werkblick/scripts/01-install-docker.sh"
  }

  provisioner "file" {
    source = "${path.root}/scripts/02-deploy-openwebui.sh"
    destination = "/tmp/werkblick/scripts/02-deploy-openwebui.sh"
  }

  provisioner "file" {
    source = "${path.root}/scripts/03-seed-tickets.py"
    destination = "/tmp/werkblick/scripts/03-seed-tickets.py"
  }

  provisioner "file" {
    source = "${path.root}/scripts/03a-setup-customers.py"
    destination = "/tmp/werkblick/scripts/03a-setup-customers.py"
  }

  provisioner "file" {
    source = "${path.root}/scripts/03b-deploy-portal.sh"
    destination = "/tmp/werkblick/scripts/03b-deploy-portal.sh"
  }

  provisioner "file" {
    source = "${path.root}/scripts/03c-deploy-rag.sh"
    destination = "/tmp/werkblick/scripts/03c-deploy-rag.sh"
  }

  provisioner "file" {
    source = "${path.root}/portal/app.py"
    destination = "/tmp/werkblick/portal/app.py"
  }

  provisioner "file" {
    source = "${path.root}/portal/requirements.txt"
    destination = "/tmp/werkblick/portal/requirements.txt"
  }

  provisioner "file" {
    source = "${path.root}/portal/werkblick-portal.service"
    destination = "/tmp/werkblick/portal/werkblick-portal.service"
  }

  provisioner "file" {
    source = "${path.root}/portal/static/"
    destination = "/tmp/werkblick/portal/static"
  }

  provisioner "file" {
    source = "${path.root}/portal/templates/"
    destination = "/tmp/werkblick/portal/templates"
  }

  provisioner "file" {
    source = "${path.root}/offline/portal/"
    destination = "/tmp/werkblick/offline/portal"
  }

  provisioner "file" {
    content = var.portal_passwords
    destination = "/tmp/werkblick/passwords.json"
  }

  provisioner "shell" {
    execute_command = "echo '${var.password}' | sudo -S -E bash '{{ .Path }}'"
    timeout = "90m" 
    inline = [
      "set -euo pipefail",
      "install -d -m 0755 /opt/rag-lab/scripts",
      "install -m 0755 /tmp/werkblick/scripts/01-install-docker.sh /tmp/werkblick/scripts/02-deploy-openwebui.sh /tmp/werkblick/scripts/03-seed-tickets.py /opt/rag-lab/scripts/",
      "trap 'rm -rf /tmp/werkblick' EXIT",
      "bash /opt/rag-lab/scripts/01-install-docker.sh",
      "bash /opt/rag-lab/scripts/02-deploy-openwebui.sh",
      "/opt/rag-lab/venv/bin/python /opt/rag-lab/scripts/03-seed-tickets.py",
      "bash /tmp/werkblick/scripts/03b-deploy-portal.sh /tmp/werkblick/passwords.json",
      "bash /tmp/werkblick/scripts/03c-deploy-rag.sh /tmp/werkblick/passwords.json",
      "apt-get clean",
    ]
  }
}

variable "output_directory" {
  type = string
  default = ""
}
