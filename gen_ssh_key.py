import subprocess
import os

key_path = os.path.expanduser('~/.ssh/id_ed25519')
if os.path.exists(key_path):
    print("SSH key already exists at", key_path)
else:
    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    # Generate key with empty passphrase using subprocess stdin
    proc = subprocess.Popen(
        ['ssh-keygen', '-t', 'ed25519', '-C', 'chenye@live.com', '-f', key_path],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    # Send empty passphrase twice (for key and confirmation)
    out, err = proc.communicate(input='\n\n')
    print(out)
    print(err)

# Read and display public key
pub_path = key_path + '.pub'
if os.path.exists(pub_path):
    with open(pub_path, 'r') as f:
        print("\n=== PUBLIC KEY ===")
        print(f.read())
