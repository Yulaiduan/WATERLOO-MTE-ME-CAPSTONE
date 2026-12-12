# Jetson operator checklist

[Handoff](README.md) · [Teammate access guide](jetson-access.md) · [IMU implementation](imu-implementation.md)

## Verified on 12 December 2026

| Layer | Observed on Horizon |
| --- | --- |
| Host | Jetson Orin Nano Super developer kit, hostname `horizon`, ARM64 Ubuntu 24.04.5 LTS, kernel `6.8.12-1029-tegra` |
| Root disk | ext4 on `/dev/nvme0n1p1`, 237 GiB partition, 238.5 GiB NVMe device |
| NVIDIA software | L4T core and bootloader 39.2.2, UEFI 39.2.2-gcid-48648412. NVIDIA CUDA components present. No JetPack metapackage or CUDA toolkit found in the initial package check. No nvcc on PATH. Exact SDK and GPU execution unverified. |
| Startup | `graphical.target`. ssh.service, ssh.socket and tailscaled.service all enabled and active. No reboot or monitor-free cold boot tested. |
| Remote access | Tailscale 1.106.5 running, OpenSSH 9.6p1. Tailscale RunSSH false. The existing operator tested public-key login and direct Tailscale traffic between two devices on the same LAN. No off-site test yet. |
| Developer tools | Python 3.12.3, Git, native GCC. Operator-local Arm GNU 13.2.1 and probe-rs 0.32.0. Existing operator verified Codex CLI 0.177.3 and an authenticated app-server handshake. No team-wide installation verified. |
| Hardware | ST-LINK V3 0483:3754, `/dev/ttyACM0` at test time, root:dialout 0660. One existing operator has dialout access. Firmware preview already installed. |

The first stage used the existing Tailscale and OpenSSH services. No network reset, router change, new public listener, JetPack upgrade or desktop streamer was required. The desktop SSH alias, personal key and private `~/Horizon` directory enabled development. The bench stage added serial permissions and user-local embedded tools. The public repo contains no machine addresses, login material, probe serial numbers or flash dumps.

### Repeat the inspection

From Windows PowerShell in the [bench folder](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/), use the reviewed [inspection script](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/inspect-jetson.sh) over SSH. On Linux with a clone, run `bash inspect-jetson.sh` in that folder instead. It needs no sudo. Keep output private.

~~~powershell
Get-Content -Raw inspect-jetson.sh | ssh -T -o BatchMode=yes horizon "tr -d '\r' | bash -s"
~~~

For the first connection, obtain the SSH server fingerprint from the Jetson console or an already trusted session and share the fingerprint out of band.

~~~bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
systemctl is-enabled tailscaled.service ssh.service ssh.socket
systemctl is-active tailscaled.service ssh.service ssh.socket
findmnt -no SOURCE,FSTYPE /
~~~

## Add a teammate

**Pending operator action.** Confirm the team's five Linux usernames with the owner first. Do not infer them from names or GitHub handles. No new user was created in this handoff. The following is a proposed Ubuntu procedure for one confirmed new user, not a record of completed provisioning.

1. Confirm the recipient's identity and the intended Tailscale account. Use a [machine share](https://tailscale.com/docs/features/sharing) or authorized tailnet membership. Review effective access policy, including existing broad grants, to limit the new access to this Jetson on TCP 22. Exchange the private DNS name and server fingerprint separately. Keep ordinary OpenSSH enabled.
2. Obtain the teammate's single-line Ed25519 **public** key over an authenticated channel. Save it in a private working directory under your own home. Check its fingerprint with the owner. Never request a private key, passphrase or Codex token.
3. In Bash on the Jetson, set the values below to the confirmed login and reviewed file. Review the output before continuing. An existing login requires an account review, not a second account or an overwritten authorized_keys file.

~~~bash
member='REPLACE_WITH_CONFIRMED_USERNAME'
pub="$HOME/REPLACE_WITH_REVIEWED_FILE.pub"
getent passwd "$member"
ssh-keygen -lf "$pub"
~~~

For a **new** login only, run the following in the same shell after verification. The block fails on a placeholder, an existing account or home directory, or a file other than one unadorned Ed25519 public key. It assumes Ubuntu adduser creates a matching primary group and a home under /home. Investigate any partial failure before retrying.

~~~bash
(
    set -eu
    [[ "$member" =~ ^[a-z][a-z0-9_-]{0,30}$ ]]
    if getent passwd "$member" >/dev/null || getent group "$member" >/dev/null; then
        echo "Existing name. Stop for account review." >&2
        exit 1
    fi
    home="/home/$member"
    test ! -e "$home" && test ! -L "$home" || exit 1
    awk 'NR != 1 || $1 != "ssh-ed25519" {exit 1} END {if (NR != 1) exit 1}' "$pub"
    ssh-keygen -lf "$pub"
    sudo adduser --disabled-password --gecos "" "$member"
    test "$(getent passwd "$member" | cut -d: -f6)" = "$home"
    test "$(id -gn "$member")" = "$member"
    sudo chmod 700 "$home"
    sudo install -d -m 700 -o "$member" -g "$member" "$home/.ssh" "$home/Horizon"
    sudo test ! -e "$home/.ssh/authorized_keys"
    sudo install -m 600 -o "$member" -g "$member" "$pub" "$home/.ssh/authorized_keys"
    id "$member"
)
~~~

This sets up key-based access for a new login only. It leaves the existing server-wide password policy untouched. Keep a recovery console and a working SSH session while the new teammate completes a second, independent [key-only test](jetson-access.md#3-configure-openssh). Review [Ubuntu user management](https://ubuntu.com/server/docs/how-to/security/user-management/) and [OpenSSH](https://ubuntu.com/server/docs/how-to/security/openssh-server/) if local defaults differ.

4. Grant serial access only to designated operators. The following command was used for the initial operator with their own username. Group membership covers other dialout devices as well. For a more restrictive deployment, review per-device access rules first.

~~~bash
sudo usermod -aG dialout "$member"
~~~

Have the member open a fresh login and check `id -nG`, `ls -l /dev/serial/by-id/` and access to the resolved device. Ordinary users need no sudo, debug probe programming access or direct Jetson GPIO/I²C/SPI permissions for this viewer. The original programming session used a temporary ACL limited to the verified ST-LINK USB node. A replug can change that path. Never reuse a cached bus number.

5. Verify the member owns their home and clone and cannot read another ordinary member's private home. Check personal Git author, Codex identity and editor login privately. Record only the pass/fail outcome. Revoke the SSH key and Tailscale access when a member leaves.

## Outstanding checks

- One Tailscale health warning involved connection-mark restoration. The running kernel lacked the checked connmark support. Direct access worked. Avoid relying on subnet-router or exit-node functionality until investigated. Do not reset the working network to clear the warning.
- A working private path does not establish that all other paths are blocked. Review IPv4 and IPv6 ingress with an authorized administrator and a recovery console. Do not disable password authentication before individual key tests and explicit approval. Keep host-specific exposure findings and recovery instructions in the private operations log.
- After separate approval, verify a monitor-free cold start and off-site reconnect. Verify GPU execution, exact CUDA/JetPack components and remaining team tools before treating the box as a fully provisioned server. Preserve the installed NVIDIA stack.
- For failures, separate Tailscale reachability, TCP 22, SSH identity, serial permissions and physical wiring in that order. An editor or dashboard error alone cannot identify which layer failed.
