# My account

In the menu with your name (top right).

<a id="contrasena"></a>

## Password

**Change password**: at least 12 characters, not a common password nor your user name. After 5 failed attempts in a
row the account is locked for 15 minutes.

<a id="preferencias"></a>

## Language and theme

The interface **language** (Spanish or English) and the **theme** (light, dark or the system's) are stored in your
account and follow you in any browser.

<a id="notificaciones"></a>

## Notifications

The **bell** in the header tells you when a run you launched finishes, even if its detail page is not open; the
number is how many are unread. Open it to see the latest ones with their operation, project, status and duration;
click one to open the run and mark it as read, and **Mark all as read** clears them.

In **Notify me about my runs** you choose which: *longer than 1 minute, and failures* (default), *all* or *none*.
You only get your own, and if you are no longer a member of the project the run does not open. They are deleted after
90 days. Checking the bell does not count as activity: the session still closes when idle.

<a id="tokens"></a>

## API tokens

They let a program, such as your CI, view and launch runs on your behalf. The page appears if your role has the *Use API
tokens* permission.

1. In **New token**, give it a name, choose its permissions and in how many days it expires (365 at most), and type
   your password.
2. Copy it when it is created and store it as a secret: it is not shown again.
3. Send it in the `Authorization` header, without cookies:

```bash
curl -H "Authorization: Bearer $UBW_TOKEN" https://server/api/v1/runs
curl -X POST -H "Authorization: Bearer $UBW_TOKEN" https://server/api/v1/projects/5/presets/3/runs
```

- *View runs*: your projects, their runs, results and downloads.
- *Launch runs*: saved runs and operations that do not write to a target database, in projects where you are an editor.

A token cannot reach connections, SQL, administration or other tokens. You can have 10 active ones. **Revoke** disables it
immediately; they are also revoked if your account is deactivated or your role changes. Changing your password does
**not** revoke them: if you think someone got into your account, revoke them too.

<a id="espacio"></a>

## My storage

How much your runs and uploaded files take up against your quota. Purging old runs frees space.
