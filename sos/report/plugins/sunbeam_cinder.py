# Copyright (C) 2026 Canonical Ltd.
#
# This file is part of the sos project: https://github.com/sosreport/sos
#
# This copyrighted material is made available to anyone wishing to use,
# modify, copy, or redistribute it subject to the terms and conditions of
# version 2 of the GNU General Public License.
#
# See the LICENSE file in the source distribution for further information.

from sos.report.plugins import Plugin, UbuntuPlugin


class SunbeamCinder(Plugin, UbuntuPlugin):
    """Collects data from sunbeam (Canonical OpenStack) storage nodes.

    Storage nodes in a sunbeam deployment run the cinder-volume snap, and
    additionally the cinder-volume_noha snap instance when non-HA storage
    backends are deployed.

    This plugin collects the snap configuration (via `snap get`), the status
    and journal logs of the snap services, and the contents of the snaps'
    common directories under /var/snap. Credentials, secrets and key material
    found in the collected data are obfuscated.
    """

    short_desc = "Sunbeam Cinder (storage node)"

    plugin_name = "sunbeam_cinder"
    profiles = ('cloud',)
    packages = ('cinder-volume', 'cinder-volume_noha')

    snaps = ('cinder-volume', 'cinder-volume_noha')

    def setup(self):

        for snap in self.snaps:
            if not self.is_installed(snap):
                continue

            self.add_service_status(f'snap.{snap}.*')
            self.add_journal(units=f'snap.{snap}.*')
            self.add_cmd_output(f'snap get {snap} -d')
            self.add_copy_spec(f'/var/snap/{snap}/common')

            # the image conversion scratch space can hold large amounts of
            # temporary data
            self.add_forbidden_path(
                f'/var/snap/{snap}/common/lib/cinder/conversion'
            )

    def postproc(self):

        for snap in self.snaps:
            common_dir = f'/var/snap/{snap}/common'

            # the snap configuration is a json document and holds
            # credentials, secrets and key material
            self.do_cmd_output_sub(
                f'snap get {snap} -d',
                r'("[^"]*(password|secret|token|key)[^"]*":\s*")[^"]*(")',
                r'\1******\3'
            )
            # credentials embedded in urls, e.g. database.url or rabbitmq.url
            crash_override = r'(://[^:"/]*:)[^@"]*(@)'
            self.do_cmd_output_sub(
                f'snap get {snap} -d', crash_override, r'\1******\2'
            )

            # cinder and storage backend configuration files
            protect_keys = [
                ".*_pass(wd|word)?",
                ".*_token",
                ".*_key",
                "password",
                "rbd_secret_uuid",
            ]
            connection_keys = ["connection", "transport_url"]

            self.do_path_regex_sub(
                fr'{common_dir}/etc/cinder/.*',
                fr'(^\s*({"|".join(protect_keys)})\s*=\s*)(.*)',
                r"\1******"
            )
            self.do_path_regex_sub(
                fr'{common_dir}/etc/cinder/.*',
                fr'(^\s*({"|".join(connection_keys)})\s*=\s*(.*)'
                r'://(\w*):)(.*)(@(.*))',
                r"\1******\6"
            )

            # ceph keyrings hold the actual client keys
            self.do_path_regex_sub(
                fr'{common_dir}/etc/ceph/.*keyring',
                r'(^\s*key\s*=\s*)(.*)',
                r"\1******"
            )

            # storage backends can materialise private keys on disk
            self.do_file_private_sub(fr'{common_dir}/.*')


# vim: et ts=4 sw=4
