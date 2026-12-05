// An address the app does not have (an old link, a typing mistake) starts at the beginning.
import { Redirect } from 'expo-router';

export default function NotFound() {
  return <Redirect href="/" />;
}
