"""Validación de NIF españoles: CIF de sociedades, DNI y NIE."""
import re

_LETRAS_DNI = 'TRWAGMYFPDXBNJZSQVHLCKE'
_LETRAS_CIF = 'JABCDEFGHI'


def normalizar(nif):
    nif = re.sub(r'[\s.\-]', '', str(nif or '')).upper()
    return nif[2:] if nif.startswith('ES') and len(nif) == 11 else nif


def validar(nif):
    """Devuelve (nif_normalizado, error). error es None si el NIF es válido."""
    n = normalizar(nif)
    if not re.fullmatch(r'[A-Z0-9]{9}', n):
        return n, 'Un NIF tiene 9 caracteres (por ejemplo B12345678).'
    if re.fullmatch(r'[0-9]{8}[A-Z]', n):
        ok = _LETRAS_DNI[int(n[:8]) % 23] == n[8]
        return n, None if ok else 'La letra del DNI no es correcta.'
    if re.fullmatch(r'[XYZ][0-9]{7}[A-Z]', n):
        ok = _LETRAS_DNI[int(str('XYZ'.index(n[0])) + n[1:8]) % 23] == n[8]
        return n, None if ok else 'La letra del NIE no es correcta.'
    if re.fullmatch(r'[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]', n):
        d = n[1:8]
        pares = sum(int(d[i]) for i in (1, 3, 5))
        impares = sum(sum(divmod(int(d[i]) * 2, 10)) for i in (0, 2, 4, 6))
        c = (10 - (pares + impares) % 10) % 10
        if n[0] in 'PQRSNW':
            validos = {_LETRAS_CIF[c]}
        elif n[0] in 'ABEH':
            validos = {str(c)}
        else:
            validos = {str(c), _LETRAS_CIF[c]}
        return n, None if n[8] in validos else 'El dígito de control del NIF no es correcto. Revisa que esté bien escrito.'
    return n, 'No parece un NIF español válido.'


def es_sociedad(nif):
    return bool(re.fullmatch(r'[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]', normalizar(nif)))
