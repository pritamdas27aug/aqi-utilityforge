// Browser entry point. The classic script uses a dynamic import so the
// existing HTML can keep loading this file while the app itself is modular.
import('./js/bootstrap.js').catch((error) => {
  console.error('UtilityForge could not start.', error);
});
