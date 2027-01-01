import os
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

from . import debug, info


def join_with_script_dir(path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), path)


def _restrict_private_key_permissions(path: str) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


def _generate_rsa_key(dest_path: str, bits: int = 2048) -> None:
    dest_dir = os.path.dirname(os.path.abspath(dest_path))
    fd, tmp_key = tempfile.mkstemp(prefix=".moto-key-", suffix=".key", dir=dest_dir)
    os.close(fd)
    try:
        _restrict_private_key_permissions(tmp_key)
        subprocess.run(
            ["openssl", "genrsa", "-out", tmp_key, str(bits)],
            check=True,
            capture_output=True,
        )
        _restrict_private_key_permissions(tmp_key)
        os.replace(tmp_key, dest_path)
    except Exception:
        if os.path.exists(tmp_key):
            os.remove(tmp_key)
        raise


def _generate_ca_pair(cakey_path: str, cacert_path: str) -> None:
    dest_dir = os.path.dirname(os.path.abspath(cakey_path))
    fd_key, tmp_cakey = tempfile.mkstemp(
        prefix=".moto-ca-", suffix=".key", dir=dest_dir
    )
    os.close(fd_key)
    fd_crt, tmp_cacert = tempfile.mkstemp(
        prefix=".moto-ca-", suffix=".crt", dir=dest_dir
    )
    os.close(fd_crt)
    try:
        _restrict_private_key_permissions(tmp_cakey)
        subprocess.run(
            ["openssl", "genrsa", "-out", tmp_cakey, "2048"],
            check=True,
            capture_output=True,
        )
        _restrict_private_key_permissions(tmp_cakey)
        subprocess.run(
            [
                "openssl",
                "req",
                "-new",
                "-x509",
                "-days",
                "365",
                "-key",
                tmp_cakey,
                "-out",
                tmp_cacert,
                "-subj",
                "/CN=Moto Proxy Local Test CA",
                "-addext",
                "basicConstraints=critical,CA:TRUE,pathlen:0",
                "-addext",
                "keyUsage=critical,keyCertSign,cRLSign",
            ],
            check=True,
            capture_output=True,
        )
        os.replace(tmp_cakey, cakey_path)
        os.replace(tmp_cacert, cacert_path)
    except Exception:
        for tmp_path in (tmp_cakey, tmp_cacert):
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        raise


class CertificateCreator:
    cakey = join_with_script_dir("ca.key")
    cacert = join_with_script_dir("ca.crt")
    certkey = join_with_script_dir("cert.key")
    certdir = join_with_script_dir("certs/")

    lock = threading.Lock()

    def __init__(self, base_dir: str | None = None) -> None:
        resolved_dir = base_dir or os.environ.get("MOTO_PROXY_CERT_DIR")
        if resolved_dir:
            self.base_dir = os.path.abspath(resolved_dir)
            self.cakey = os.path.join(self.base_dir, "ca.key")
            self.cacert = os.path.join(self.base_dir, "ca.crt")
            self.certkey = os.path.join(self.base_dir, "cert.key")
            self.certdir = os.path.join(self.base_dir, "certs")
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))
            self.cakey = CertificateCreator.cakey
            self.cacert = CertificateCreator.cacert
            self.certkey = CertificateCreator.certkey
            self.certdir = CertificateCreator.certdir

    def _ensure_ca_files_locked(self) -> None:
        os.makedirs(self.base_dir, exist_ok=True)
        os.makedirs(self.certdir, exist_ok=True)
        if not (os.path.isfile(self.cakey) and os.path.isfile(self.cacert)):
            debug(f"Generating local proxy CA key/certificate in {self.base_dir}...")
            _generate_ca_pair(self.cakey, self.cacert)
        if not os.path.isfile(self.certkey):
            debug(f"Generating local proxy leaf key in {self.certkey}...")
            _generate_rsa_key(self.certkey)

    def ensure_ca_files(self) -> None:
        with CertificateCreator.lock:
            self._ensure_ca_files_locked()

    def get_ca_cert_bytes(self) -> bytes:
        self.ensure_ca_files()
        with open(self.cacert, "rb") as f:
            return f.read()

    def validate(self) -> None:
        os.makedirs(self.certdir, exist_ok=True)
        # Verify the `certs` dir is writable before generating CA keys on first use
        try:
            test_file_location = os.path.join(self.certdir, f"{uuid4()}.txt")
            debug(
                f"Writing test file to {test_file_location} to verify the directory is writable..."
            )
            with open(test_file_location, "w") as file:
                file.write("test")
            os.remove(test_file_location)
        except Exception:
            info("Failed to write test file")
            info(f"The directory {self.certdir} does not seem to be writable")
            raise

        self.ensure_ca_files()

        if not os.path.isfile(self.cakey):
            raise Exception(f"Cannot find {self.cakey}")
        if not os.path.isfile(self.cacert):
            raise Exception(f"Cannot find {self.cacert}")
        if not os.path.isfile(self.certkey):
            raise Exception(f"Cannot find {self.certkey}")
        if not os.path.isdir(self.certdir):
            raise Exception(f"Cannot find {self.certdir}")

    def create(self, path: str) -> str:
        """
        Create an SSL certificate for the supplied hostname.
        This method will return a path to the certificate.
        """
        full_name = path.split(":")[0]

        with CertificateCreator.lock:
            self._ensure_ca_files_locked()

            # We don't want to create certificates for every possible endpoint
            # Especially with randomly named S3-buckets

            # We can create certificates that match wildcards to reduce the total number
            # For example:
            # Hostname:      somebucket.s3.amazonaws.com
            # Certificate:   *.s3.amazonaws.com
            #
            # All requests that match this wildcard certificate will reuse it

            wildcard_name = f"*.{'.'.join(full_name.split('.')[1:])}"
            # In Linux we could use asterisk as part of the filename, but not on Windows
            # So we need to pick a different (unique) filename that works everywhere
            wildcard_filename = f"_.{'.'.join(full_name.split('.')[1:])}"
            certdir = self.certdir.rstrip("/\\")
            server_csr = os.path.join(certdir, f"{wildcard_filename}.csr")

            # Verify if the certificate already exists
            certpath = os.path.join(certdir, f"{wildcard_filename}.crt")
            if not os.path.isfile(certpath):
                # Create a Config-file that contains the wildcard-name
                tmpl_path = join_with_script_dir(os.path.join("certs", "req.conf.tmpl"))
                with open(tmpl_path) as f:
                    config_template = f.read()
                config_template = config_template.replace("{{full_name}}", full_name)
                config_template = config_template.replace(
                    "{{wildcard_name}}", wildcard_name
                )
                config_template_name = os.path.join(
                    certdir, f"{wildcard_filename}.conf"
                )
                with open(config_template_name, "w") as f:
                    f.write(config_template)

                # Create a Certificate Signing Request
                #
                subject = f"/CN={full_name}"[0:64]
                commands = [
                    "openssl",
                    "req",
                    "-new",
                    "-key",
                    self.certkey,
                    "-out",
                    server_csr,
                    "-subj",
                    subject,
                    "-config",
                    config_template_name,
                ]

                subprocess.run(commands, check=True, capture_output=True)
                debug(f"Created CSR in {server_csr}")

                # Create the actual certificate used by the requests
                subprocess.run(
                    [
                        "openssl",
                        "x509",
                        "-req",
                        "-in",
                        server_csr,
                        "-days",
                        "3650",
                        "-CA",
                        self.cacert,
                        "-CAkey",
                        self.cakey,
                        "-set_serial",
                        f"{int(time.time() * 1000)}",
                        "-out",
                        certpath,
                        "-extensions",
                        "req_ext",
                        "-extfile",
                        config_template_name,
                    ],
                    check=True,
                    capture_output=True,
                )
                debug(f"Created certificate for {path} called {certpath}")
                os.remove(server_csr)
                os.remove(config_template_name)
                debug(f"Removed intermediate certificates for {certpath}")
        return certpath
