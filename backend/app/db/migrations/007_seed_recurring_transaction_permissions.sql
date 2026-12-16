-- LM-28: Seed recurring transaction permissions.

INSERT INTO permissions (name, resource, action, description)
VALUES
    ('recurring:create', 'recurring', 'create',
     'Create recurring transactions owned by the authenticated user.'),
    ('recurring:read', 'recurring', 'read',
     'Read recurring transactions owned by the authenticated user.'),
    ('recurring:update', 'recurring', 'update',
     'Update recurring transactions owned by the authenticated user.'),
    ('recurring:delete', 'recurring', 'delete',
     'Delete recurring transactions owned by the authenticated user.')
ON CONFLICT (name) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles AS r
CROSS JOIN permissions AS p
WHERE r.name = 'USER'
  AND p.name IN (
      'recurring:create',
      'recurring:read',
      'recurring:update',
      'recurring:delete'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;