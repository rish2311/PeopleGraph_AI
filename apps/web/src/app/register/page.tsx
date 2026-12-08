import type { Metadata } from 'next';
import RegisterForm from './register-form';

export const metadata: Metadata = {
  title: 'Create account | PeopleGraph AI',
  description: 'Create your PeopleGraph AI account with your work email.',
};

export default function RegisterPage() {
  return <RegisterForm />;
}
