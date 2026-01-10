import Footer from "~/components/footer";
import Navbar from "~/components/navbar";

export function meta() {
  return [
    { title: "Privacy Policy - Lua" },
    { name: "description", content: "Our privacy policy." },
  ];
}

export default function PrivacyPage() {
  return (
    <div className="flex min-h-screen flex-col bg-black text-white">
      <Navbar />
      <main className="flex-1 px-6 py-20">
        <div className="mx-auto max-w-xl">
          <header className="mb-14">
            <h1 className="font-serif text-4xl text-white">Privacy Policy</h1>
            <p className="mt-3 text-base text-neutral-400">
              We take our best efforts and responsibility to keep your data
              private. This policy explains how we handle your information.
            </p>
          </header>
          <section className="space-y-8">
            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Data Collection and Use
              </h2>
              <p className="text-sm text-neutral-400">
                When you use our website or product, we collect information on
                all aspects of your interaction—page visits, feature usage,
                error logs, and preferences via first-party and third-party
                tools. This data is used exclusively to improve performance,
                features, and user experience. We do not share it with third
                parties or use it for advertising or profiling.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                User-uploaded Files & Content
              </h2>
              <p className="text-sm text-neutral-400">
                Any content you provide, such as prompts or uploaded files, are
                retained only for as long as necessary to deliver the requested
                service and improve our models. We may use anonymized and
                aggregated content to train our AI. You can request the deletion
                of your content at any time.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Account Information
              </h2>
              <p className="text-sm text-neutral-400">
                We store and use your account details (such as name and email)
                solely to manage your account and provide our services. When you
                delete your account, all personally identifiable information is
                removed. Anonymized user metadata may be kept for internal
                analytics.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Third Party Integrations
              </h2>
              <p className="text-sm text-neutral-400">
                We use third-party services to enable certain features, like
                “Sign in with Google” OAuth and payment processing with Stripe.
                Those providers may collect and process your data under their
                own privacy policies, and we aren’t responsible for how they
                handle it.
              </p>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-normal text-white">
                Updates to this Policy
              </h2>
              <p className="text-sm text-neutral-400">
                We reserve the right to change this Privacy Policy at any time.
                If we do, we’ll post the new version on our website with a new
                “Effective Date.” Unless stated otherwise, changes take effect
                as soon as the updated policy is live.
              </p>
            </div>
          </section>
        </div>
      </main>
      <Footer />
    </div>
  );
}
