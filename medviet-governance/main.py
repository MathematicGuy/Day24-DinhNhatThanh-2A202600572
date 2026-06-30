import spacy

# nlp = spacy.load("vi_core_news_lg")
# doc = nlp("Trí tuệ nhân tạo rất phát triển tại Hà Nội.")
# for token in doc:
#     print(token.text, token.pos_)

from src.encryption.vault import SimpleVault
vault = SimpleVault()

# Test round-trip
original = "Nguyen Van A - CCCD: 012345678901"
encrypted = vault.encrypt_data(original)
print("Encrypted:", encrypted)

decrypted = vault.decrypt_data(encrypted)
print("Decrypted:", decrypted)
assert decrypted == original, "Encryption round-trip FAILED!"
print("✓ Encryption test passed")

# if __name__ == "__main__":
#     main()
