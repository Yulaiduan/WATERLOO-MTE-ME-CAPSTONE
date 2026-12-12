# Get your own Horizon login

[Hardware handoff](README.md) · [Administrator checklist](jetson-admin.md) · [IMU bench](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md)

A new teammate needs three things from the operator. Confirm your Linux username, request access to the Jetson in Tailscale, and exchange your **public** SSH key and the Jetson's host fingerprint privately. GitHub access is separate. Only the original operator's account has been tested. No account or invitation for Yulai is assumed.

## 1. Check the private network

Install [Tailscale](https://tailscale.com/download) and sign in with your own account. Accept the team invitation or the Jetson machine share. Ask the administrator for its Tailscale DNS name or address. For a [shared machine](https://tailscale.com/docs/features/sharing), use its full MagicDNS name or Tailscale IP. The short name may only work within the same tailnet.

On Windows, open PowerShell and replace the placeholder. Keep addresses, screenshots of peer lists and invite links out of Git.

~~~powershell
$target = 'REPLACE_WITH_PRIVATE_TAILSCALE_NAME_OR_IP'
tailscale ping --c 3 $target
Test-NetConnection -ComputerName $target -Port 22
~~~

Expect a Tailscale reply and `TcpTestSucceeded : True`. A relay can work. Check the reported interface and destination to ensure the connection uses Tailscale. Horizon uses ordinary OpenSSH on TCP 22 over this private route. Leave Tailscale SSH off. No router port forwarding, public tunnel or inbound dashboard port is needed.

## 2. Create a personal key

Use the [Windows OpenSSH client](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement) or your platform's OpenSSH. These commands are an onboarding template. Skip generation if this key already exists. Use a passphrase.

~~~powershell
$key = "$HOME/.ssh/id_ed25519_horizon"
New-Item -ItemType Directory -Force "$HOME/.ssh" | Out-Null
if (!(Test-Path $key) -and !(Test-Path "$key.pub")) {
    ssh-keygen -t ed25519 -f $key -C "Horizon workstation"
}
ssh-keygen -lf "$key.pub"
Get-Content "$key.pub"
~~~

Send only the single line from the **.pub** file to the administrator. Confirm its fingerprint through a trusted channel. Keep the private file, passphrase, Git tokens and Codex session on your own machines. Wait for the administrator to confirm your login and install the public key.

## 3. Configure OpenSSH

Merge this block into your desktop's `~/.ssh/config` (Windows uses `$HOME/.ssh/config`, without a .txt suffix). Replace both placeholders. Edit any existing Horizon block instead of creating a duplicate. Put specific host rules before wildcard defaults.

~~~sshconfig
Host horizon
    HostName REPLACE_WITH_PRIVATE_TAILSCALE_NAME_OR_IP
    User REPLACE_WITH_CONFIRMED_LINUX_USERNAME
    IdentityFile ~/.ssh/id_ed25519_horizon
    IdentitiesOnly yes
    ForwardAgent no
    ServerAliveInterval 15
    ServerAliveCountMax 3
~~~

Run these locally. On the first connection, compare the ED25519 host fingerprint with the administrator's value before accepting. Stop on a mismatch. If a different host key type appears, verify that type with the operator too.

~~~powershell
ssh -G horizon | Select-String '^(user|hostname|identityfile) '
ssh -o PreferredAuthentications=publickey horizon 'id -un; hostname; pwd'
~~~

Expect your own username, `horizon` and your own home directory. The dashboard requires noninteractive login. Load your passphrase-protected key into your own running agent with `ssh-add $key` from the same PowerShell session. If no agent is available, follow [Microsoft's ssh-agent setup](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement). Check again from the environment that launches the viewer.

~~~powershell
ssh -o BatchMode=yes -o PreferredAuthentications=publickey horizon 'id -un; hostname; pwd'
~~~

## Your own workspace

The Windows viewer runs from your local checkout. A Jetson clone is useful for development and native builds. After `ssh horizon`, run these Linux commands once per account. Use an empty destination. For an existing checkout, inspect `git status -sb` and follow [the update procedure](../../setup.md#main-and-local-hooks).

~~~bash
umask 077
mkdir -p "$HOME/Horizon"
cd "$HOME/Horizon"
git clone https://github.com/Yulaiduan/WATERLOO-MTE-ME-CAPSTONE.git
cd WATERLOO-MTE-ME-CAPSTONE
git config --local core.hooksPath .githooks
git status -sb
~~~

Set your own repository-local Git author and email. The public clone needs no token. Pushing requires your own collaborator access and authentication. Never copy another member's home, Git configuration, SSH keys, credential store or `~/.codex`. Leave `CODEX_HOME` and credential helpers private to your login.

- **VS Code** · Install [Remote - SSH](https://code.visualstudio.com/docs/remote/ssh-tutorial), run **Remote-SSH: Connect to Host…**, pick `horizon` and open your clone under `~/Horizon`. Check the remote terminal with `id -un` and `pwd`. Confirm ARM64 support for any additional extensions.
- **ChatGPT Desktop / Codex** · Follow [Connect to an SSH host](https://learn.chatgpt.com/docs/remote-connections#connect-to-an-ssh-host). In Settings → Connections, add or enable the SSH host, then choose your own remote project folder. Start a remote chat and check `hostname`, `id -un` and `pwd`. A local chat may still have a local working directory.
- **Codex CLI** · In your own Jetson login, check `command -v codex`, `codex --version` and `codex login status`. If missing, arrange a [per-user CLI installation](https://developers.openai.com/codex/cli/). Authenticate with your own account. The existing operator's installation does not prove availability for new users.

## If it fails

| Symptom | Check next |
| --- | --- |
| Name fails but the private IP works | Verify the full MagicDNS name, DNS settings and machine share. |
| Tailscale responds but TCP 22 fails | Ask the operator to check grants, OpenSSH and the host firewall. Keep the recovery session open. |
| Permission denied or interactive-only access | Confirm the resolved login, key fingerprint, agent and authorized key permissions. Test BatchMode again. |
| Host identity changed | Stop and verify the new fingerprint independently before editing known_hosts. |
| No board or port busy | Check CN1 and the data cable, ask the current operator to release the port and verify dialout in a fresh SSH login. |
| Dashboard opens with old angles | Check LIVE and age. Reload after a restart. A local viewer link only works while its local process is running. |

The operator tested OpenSSH keys, the remote app-server handshake and live USB streaming. A second user's onboarding, off-site login and editor sessions remain to be tested.
