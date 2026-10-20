# Private encrypted relay only

Upload **only** the single AES-256-GCM/RSA-OAEP encrypted archive
`WORLDIFACT_RAPPER_PRIVATE_R2_SEALED_TRANSFER_20261020.zip` here.

Never commit unencrypted reference images, original ZIP archives, model checkpoint
weights, API tokens, RSA private keys, signed URLs or customer data.

The exact ciphertext checksum is already pinned in the protected
GitHub Actions workflow. A nonmatching payload is rejected before R2 access.
