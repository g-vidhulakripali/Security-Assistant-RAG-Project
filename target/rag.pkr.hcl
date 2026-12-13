# this file builds the vm (the computer in which students will attck)
# it installs without internet,from the iso that fetch-offline.sh downloads
#and finally finished vm is saved in target/output


packer {
  required_plugins {
    qemu = {
      source  = "github.com/hashicorp/qemu"
      version = ">= 1.1.0"
    }
  }
}

# debain iso file name
variable "iso_file" {
  type    = string
  default = "debian-13.8.0-amd64-netinst.iso"
}

variable "iso_checksum" {

  default = "sha256:3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
}
