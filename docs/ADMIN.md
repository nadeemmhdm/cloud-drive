# Administration

- **First run:** enter the setup code (`sudo clouddrive setup-code`).
- **Users:** create, block, set quotas, issue temporary passwords and revoke sessions in Admin Portal > Users.
- **Quotas:** 0 to 60 GB each. The sum can never exceed the usable budget (disk size minus a reserve).
- **Privacy:** the portal gives administrators no access to users' files.
- **Lost admin password:** `sudo clouddrive create-admin USERNAME`.
- **Settings from the terminal:** `sudo clouddrive config` lists them; `sudo clouddrive config KEY VALUE` changes one
  (`port`, `bind`, `hostname`, `extra_hosts`, `reserve_gb`, `backup_interval_hours`, `backup_keep`, `trash_days`,
  `update_check`, `auto_update`, `https`, `trust_proxy`, `allow_remote`).

`allow_remote` removes the local-network restriction. Leave it off unless you have set up HTTPS and understand the risk.

## Upload size limit

Admin Portal > Settings > **Largest single file (MB)** sets the biggest file one upload may contain. The default is 5120 MB (5 GB).
Enter 0 for no limit other than each person's storage quota. The limit is checked on the server, so it also applies to people
uploading into a folder that was shared with them. Files already stored are not affected when you lower it.
