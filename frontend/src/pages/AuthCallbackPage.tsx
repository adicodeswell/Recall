import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { useAuth } from "../context/AuthContext";

export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const { setToken } = useAuth();
  const navigate = useNavigate();
  const error = params.get("error");
  const token = params.get("token");

  useEffect(() => {
    if (error) {
      return;
    }
    if (token) {
      setToken(token);
      navigate("/", { replace: true });
    } else {
      navigate("/login", { replace: true });
    }
  }, [token, error, setToken, navigate]);

  if (error) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-paper px-4">
        <div className="w-full max-w-md space-y-4">
          <ErrorAlert message={error} />
          <Button onClick={() => navigate("/login", { replace: true })}>
            Back to sign in
          </Button>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper text-sm text-ink-muted">
      Completing sign in...
    </main>
  );
}
