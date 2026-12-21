-- Portfolio names are free text; keep PANs, email addresses and phone numbers out of them, as
-- for client nicknames. Rows that would break this are renamed first so the check can be added.
update portfolios set label = 'Renamed portfolio'
where upper(label) ~ '[A-Z]{5}[0-9]{4}[A-Z]' or label like '%@%' or label ~ '[0-9]{10}';

alter table portfolios drop constraint if exists portfolios_label_private;
alter table portfolios add constraint portfolios_label_private check (
  upper(label) !~ '[A-Z]{5}[0-9]{4}[A-Z]' and label not like '%@%' and label !~ '[0-9]{10}'
);
