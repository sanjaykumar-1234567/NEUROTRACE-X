import re
import httpx

r2 = httpx.get("https://analyse.kmi.open.ac.uk/open_dataset", follow_redirects=True, timeout=20)
hrefs = re.findall(r'href=["\']([^"\']+)["\']', r2.text, re.I)
print("OULAD hrefs matching data/zip/download:", [h for h in hrefs if any(k in h.lower() for k in ("zip", "data", "download", "csv"))][:20])
tables = re.findall(r'\b(courses|assessments|vle|studentInfo|studentRegistration|studentAssessment|studentVle)\b', r2.text)
print("OULAD tables mentioned on official page:", sorted(set(tables)))
