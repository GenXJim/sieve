-- OPTIONAL, macOS only. Intake through Mail.app instead of Gmail or a folder of .eml files.
-- usage: osascript extract_mail.applescript DAYS OUTDIR ACCOUNT MAILBOX SENDER1 [SENDER2 ...]
--   ACCOUNT / MAILBOX: the Mail.app account name and mailbox (for example "iCloud" and "INBOX").
--   SENDERn: a fragment that must appear in the From header (from your config's sender_match values).
-- Saves each matching email from the last DAYS days as OUTDIR/N.eml and appends one line per
-- email (N, Mail message id, date, sender, subject) to OUTDIR/index.tsv. Read only: it changes
-- nothing in your mailbox. It quits Mail afterwards only if this script launched it.
-- Mail can return the same message twice from one "whose" query (measured: 8 of 33 on a
-- 7-day iCloud read), so each Message-ID header is saved once; parse_news.py drops any
-- duplicate that still gets through.
on run argv
	set nDays to (item 1 of argv) as integer
	set dirP to item 2 of argv
	set acct to item 3 of argv
	set mbName to item 4 of argv
	set fams to items 5 thru -1 of argv
	tell application "System Events" to set wasRunning to (name of processes) contains "Mail"
	tell application "Mail"
		launch
		delay 3
		set mb to mailbox mbName of account acct
		-- A Mail that was just launched is still syncing: a read straight away missed a whole
		-- day of issues and returned others twice (measured 10 Dec 2026). Ask for new mail, then
		-- wait until the mailbox count holds still for two checks in a row (at most about 60 s).
		try
			check for new mail for account acct
		end try
		set lastCount to -1
		set steady to 0
		repeat 20 times
			delay 3
			set c to count of messages of mb
			if c = lastCount then
				set steady to steady + 1
				if steady ≥ 2 then exit repeat
			else
				set steady to 0
			end if
			set lastCount to c
		end repeat
		set d to (current date) - nDays * days
		set msgs to (every message of mb whose date received > d)
		set n to 0
		set seenIds to {}
		repeat with m in msgs
			set s to sender of m
			set ok to false
			repeat with f in fams
				if s contains (contents of f) then set ok to true
			end repeat
			if ok then
				set hid to ""
				try
					set hid to (message id of m) as string
				end try
				if hid is not "" and seenIds contains hid then set ok to false
				if hid is not "" then set end of seenIds to hid
			end if
			if ok then
				set n to n + 1
				set src to source of m
				set fh to open for access POSIX file (dirP & "/" & (n as string) & ".eml") with write permission
				set eof of fh to 0
				write src to fh as «class utf8»
				close access fh
				set subj to subject of m
				set mid to (id of m) as string
				set dd to date received of m
				set iso to (year of dd as string) & "-" & text -2 thru -1 of ("0" & ((month of dd) as integer)) & "-" & text -2 thru -1 of ("0" & (day of dd))
				do shell script "printf '%s\t%s\t%s\t%s\t%s\n' " & quoted form of (n as string) & " " & quoted form of mid & " " & quoted form of iso & " " & quoted form of (s as string) & " " & quoted form of (subj as string) & " >> " & quoted form of (dirP & "/index.tsv")
			end if
		end repeat
		if not wasRunning then quit
		return n
	end tell
end run
