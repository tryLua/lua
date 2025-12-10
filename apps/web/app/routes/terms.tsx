import Footer from "~/components/footer";
import Navbar from "~/components/navbar";

export function meta() {
  return [
    { title: "Terms of Service - Lua" },
    { name: "description", content: "Our terms of service." },
  ];
}

export default function TermsPage() {
  return (
    <div className="flex min-h-screen flex-col bg-black text-white">
      <Navbar />
      <main className="flex-1 px-6 py-20">
        <div className="mx-auto max-w-xl">
          <header className="mb-14">
            <h1 className="font-serif text-4xl text-white">Terms of Service</h1>
            <p className="mt-3 text-base text-neutral-400">
              By accessing or using our Services, you agree to be bound by these
              Terms.
            </p>
          </header>
          <section className="space-y-8">
            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Use of Our Services
              </h2>
              <p className="text-sm text-neutral-400">
                You must be at least 13 years old to use our Services. You are
                responsible for your conduct and any data, text, information, or
                other materials ("Content") that you submit to the Services. You
                agree to comply with all applicable laws and regulations.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">User Accounts</h2>
              <p className="text-sm text-neutral-400">
                To access certain features, you may need to create an account.
                You are responsible for safeguarding your account information
                and for all activities that occur under your account. You must
                notify us immediately of any unauthorized use of your account.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Content and Ownership
              </h2>
              <p className="text-sm text-neutral-400">
                You retain ownership of the Content you create. By submitting
                Content, you grant Lua a worldwide, non-exclusive, royalty-free
                license to use, reproduce, modify, and display such Content in
                connection with providing and improving the Services.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">Termination</h2>
              <p className="text-sm text-neutral-400">
                We may terminate or suspend your access to our Services at any
                time, without prior notice or liability, for any reason,
                including if you breach these Terms. Upon termination, your
                right to use the Services will immediately cease.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Disclaimer and Liability
              </h2>
              <p className="text-sm text-neutral-400">
                The Services are provided "as is" without warranties of any
                kind. In no event shall Lua be liable for any indirect,
                incidental, special, consequential, or punitive damages.
              </p>
            </div>
          </section>
        </div>
      </main>
      <Footer />
    </div>
  );
}
