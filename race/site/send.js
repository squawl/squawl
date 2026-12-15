const send = (what, value) => fetch("/did/" + what, { method: "POST", body: JSON.stringify(value) });
