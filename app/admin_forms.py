"""Turn the account form into the register payload (no Tkinter, so it is easy to test)."""


def register_payload(form: dict[str, str]) -> dict:
    role = form["role"].upper()
    if role not in ("STUDENT", "INSTRUCTOR"):
        raise ValueError("Choose Student or Instructor.")
    payload = {"role": role}
    for key, label in (("firstName", "First name"), ("lastName", "Last name")):
        payload[key] = form.get(key, "").strip()
        if not payload[key]:
            raise ValueError(f"{label} is required.")
    payload["password"] = form.get("password", "")  # never strip a password
    if not payload["password"].strip():
        raise ValueError("Password is required.")
    middle = form.get("middleName", "").strip()
    if role == "INSTRUCTOR":
        if not middle:
            raise ValueError("Middle name is required for instructors.")
        subjects = [s.strip() for s in form.get("subjects", "").split(",") if s.strip()]
        if subjects:
            payload["subjects"] = subjects
    else:
        if form.get("program", "").strip():
            payload["program"] = form["program"].strip()
        year = form.get("yearLevel", "").strip()
        if year:
            if not year.isdecimal() or int(year) < 1:
                raise ValueError("Year level must be a whole number, 1 or more.")
            payload["yearLevel"] = int(year)
        block = form.get("block", "").strip()
        if block:
            if not block.isdecimal() or int(block) < 1:
                raise ValueError("Block must be a whole number, 1 or more.")
            payload["block"] = int(block)
    if middle:
        payload["middleName"] = middle
    return payload
