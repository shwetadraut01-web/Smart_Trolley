import re

text = """75/-
10/11/25
09/02/27
W3A
₹5.36/9"""

clean_text = text.replace('\n', ' ').upper() 
compressed = re.sub(r'\s+', '', clean_text)

print("clean_text:", clean_text)
print("compressed:", compressed)

dates = []
num_matches = re.findall(r'([0-3]?[0-9])[/-]([0-1]?[0-9])[/-]((?:20)?(?:24|25|26|27|28|29))', compressed)
print("num_matches:", num_matches)

for match in num_matches:
    d, m, full_y = match
    d = d.zfill(2)
    m = m.zfill(2)
    if len(full_y) == 2: full_y = "20" + full_y
    dates.append((int(full_y), int(m), int(d), f"{d}/{m}/{full_y}"))

if dates:
    dates.sort() # sorts by (year, month, day)
    expiry = dates[-1][3] # picks the latest date string
    print("Expiry:", expiry)

slash_dash_match = re.search(r'(\d{1,4}(?:\.\d{1,2})?)/-', clean_text)
if not slash_dash_match:
    slash_dash_match = re.search(r'(\d{1,4})/-', compressed)

if slash_dash_match:
    print("slash dash price:", slash_dash_match.group(1))

rupee_match = re.search(r'(?:₹|R)[^\d]*(\d{1,4}(?:\.\d{1,2})?)', compressed)
if rupee_match:
    print("rupee match:", rupee_match.group(1))
