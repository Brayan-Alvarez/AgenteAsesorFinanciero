import { useAppContext } from '../context/AppContext.jsx';
import Avatar from './Avatar.jsx';

/**
 * UserToggle — "Grupo" (everyone whose data you can see) or one person.
 *
 * `users` from AppContext only contains people who share their data with the
 * signed-in user, so a person on their own (or whom nobody shares with) has
 * nothing to switch between — the toggle hides itself.
 */
export default function UserToggle({ value, onChange }) {
  const { users } = useAppContext();
  if (users.length <= 1) return null;

  const opts = [
    { id: 'all', label: 'Grupo' },
    ...users.map(u => ({ id: u.id, label: u.name })),
  ];

  return (
    <div className="seg" role="tablist" aria-label="Ver datos de">
      {opts.map(o => {
        const user = users.find(u => u.id === o.id);
        return (
          <button
            key={o.id}
            role="tab"
            aria-selected={value === o.id}
            className={value === o.id ? 'active' : ''}
            onClick={() => onChange(o.id)}
          >
            {o.id === 'all' ? (
              <span style={{ display: 'inline-flex' }}>
                {users.slice(0, 3).map((u, i) => (
                  <span key={u.id} style={{ marginLeft: i > 0 ? -6 : 0 }}>
                    <Avatar user={u} />
                  </span>
                ))}
              </span>
            ) : (
              <Avatar user={user} />
            )}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
